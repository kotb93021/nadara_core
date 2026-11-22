"""SCAN-1 Part 6 — write internal scan_events (never expose to clients)."""

from __future__ import annotations

import hashlib
import hmac
import logging
import os
from datetime import datetime, timedelta
from typing import Any

from sqlmodel import Session, select

from lib.services.scan_cost_prices import estimate_call_usd

logger = logging.getLogger(__name__)

RETENTION_DAYS = 180

# Every /scan/analyze exit must record one of these outcomes (FINISH D).
REQUIRED_ANALYZE_EXIT_PATHS: frozenset[str] = frozenset(
    {
        "verdict",
        "none",
        "needs_single_product",
        "unreadable",
        "error",
        "quota_denied",
        "cache_hit",
    }
)


def _hmac_key() -> bytes:
    explicit = (os.environ.get("SCAN_EVENTS_HMAC_KEY") or "").strip()
    if explicit:
        return explicit.encode("utf-8")
    # HKDF-ish derive from existing SECRET_KEY (no new required env).
    secret = (os.environ.get("SECRET_KEY") or "nadara-dev-secret").encode("utf-8")
    return hashlib.sha256(b"scan-events-v1|" + secret).digest()


def user_hash_for_events(user_id: int | None) -> str:
    raw = str(user_id if user_id is not None else 0).encode("utf-8")
    return hmac.new(_hmac_key(), raw, hashlib.sha256).hexdigest()[:32]


def record_scan_event(
    session: Session,
    *,
    user_id: int | None,
    country: str,
    outcome: str,
    layer: str,
    ingredient_basis: str,
    calls: list[dict[str, Any]] | None,
    latency_ms: int,
    product_id: int | None = None,
) -> None:
    from models import ScanEvent

    calls = list(calls or [])
    est = 0.0
    for c in calls:
        est += estimate_call_usd(
            str(c.get("model") or ""),
            int(c.get("tokens_in") or 0),
            int(c.get("tokens_out") or 0),
        )
    try:
        row = ScanEvent(
            user_hash=user_hash_for_events(user_id),
            country=(country or "")[:8],
            outcome=(outcome or "")[:40],
            layer=(layer or "")[:40],
            ingredient_basis=(ingredient_basis or "none")[:16],
            calls=calls,
            latency_ms=int(latency_ms or 0),
            est_cost_usd=round(est, 6),
            product_id=product_id,
        )
        session.add(row)
        session.commit()
    except Exception:
        logger.exception("scan_event write failed (non-fatal)")
        try:
            session.rollback()
        except Exception:
            pass


def purge_old_scan_events(session: Session, *, days: int = RETENTION_DAYS) -> int:
    from models import ScanEvent

    cutoff = datetime.utcnow() - timedelta(days=days)
    rows = list(
        session.exec(select(ScanEvent).where(ScanEvent.created_at < cutoff)).all()
    )
    for r in rows:
        session.delete(r)
    session.commit()
    return len(rows)
