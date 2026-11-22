"""Cost guard for the paid grounded web lookup (Google Search grounding).

Env (all optional):
- ``SCAN_WEB_SEARCH_ENABLED`` (SCAN-1; absent = ON): ``false`` makes the
  web_search ladder slot an instant no-op.
- ``WEB_LOOKUP_ENABLED`` (legacy alias, default ``true``): ``false`` also
  skips the web step. Either flag false → disabled.
- ``WEB_LOOKUP_DAILY_CAP_PER_USER`` (default ``20``): attempts that reach the
  grounded step, per user, per UTC day.

Counters are best-effort and in memory: they reset on restart and are per
process (each worker keeps its own count). Logs carry no user ids.
"""

from __future__ import annotations

import logging
import os
import threading
from datetime import date, datetime, timezone

logger = logging.getLogger(__name__)

DEFAULT_DAILY_CAP_PER_USER = 20

_lock = threading.Lock()
_per_user: dict[tuple[str, date], int] = {}
_per_day_total: dict[date, int] = {}


def _utc_today() -> date:
    return datetime.now(timezone.utc).date()


def web_lookup_enabled() -> bool:
    """True when the web_search ladder slot may run.

    SCAN_WEB_SEARCH_ENABLED absent → ON. Explicit false disables.
    WEB_LOOKUP_ENABLED false also disables (legacy kill switch).
    """
    scan = (os.environ.get("SCAN_WEB_SEARCH_ENABLED") or "").strip().lower()
    if scan in {"0", "false", "no", "off"}:
        return False
    legacy = (os.environ.get("WEB_LOOKUP_ENABLED") or "").strip().lower()
    if legacy in {"0", "false", "no", "off"}:
        return False
    return True


def daily_cap_per_user() -> int:
    raw = (os.environ.get("WEB_LOOKUP_DAILY_CAP_PER_USER") or "").strip()
    try:
        value = int(raw)
    except ValueError:
        return DEFAULT_DAILY_CAP_PER_USER
    return max(0, value)


def try_consume(user_id: int | None) -> bool:
    """Count one grounded attempt for this user today; False when over the cap."""
    today = _utc_today()
    key = (str(user_id) if user_id is not None else "anon", today)
    cap = daily_cap_per_user()
    with _lock:
        for stale in [k for k in _per_user if k[1] != today]:
            del _per_user[stale]
        for stale in [d for d in _per_day_total if d != today]:
            del _per_day_total[stale]
        used = _per_user.get(key, 0)
        if used >= cap:
            capped = True
        else:
            capped = False
            _per_user[key] = used + 1
            _per_day_total[today] = _per_day_total.get(today, 0) + 1
            total = _per_day_total[today]
    if capped:
        logger.info("web_lookup_capped cap=%s", cap)
        return False
    logger.info("web_lookup_daily_count date=%s count=%s", today.isoformat(), total)
    return True


def reset_for_tests() -> None:
    with _lock:
        _per_user.clear()
        _per_day_total.clear()
