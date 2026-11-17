"""PROMPT 42A / 55B — candidates for the owned-products routine builder.

PROMPT 55B: EVERY scanned product is listed (red ones included), grouped by the
official 8 categories. Each item carries additive fields:

* ``safety_score``  — stored score
* ``passed``        — the single pass rule (``not scan_is_concerning``)
* ``has_verdict``   — False for no-verdict scans (identity-only / empty)
* ``selectable``    — False for no-verdict scans and declared-allergy hits

Red products are selectable: she decides, and the routine adds a caution line.
``excluded_count`` no longer counts red products; it only counts allergy hits
(listed but not selectable). Unknown-category products go in
``unknown_category``.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlmodel import Session, select

from lib.services.owned_products_eligibility import (
    allergy_or_sensitivity_hit,
    classify_product_category,
    scan_has_no_verdict,
    scan_is_concerning,
)
from lib.services.routine_taxonomy import CANONICAL_CATEGORIES, to_canonical_category
from lib.services.scan_display import build_display_name, scan_identity_fields
from models import ScanHistory


def _iso(dt: datetime | None) -> str | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.isoformat() + "Z"
    return dt.isoformat()


def build_routine_candidates(
    session: Session,
    *,
    user_id: int,
    language: str = "en",
    allergies: list[str] | None = None,
    include_all_scans: bool = False,
) -> dict[str, Any]:
    """Return scanned products grouped by the 8 official categories.

    PROMPT 55D stub: ``include_all_scans`` accepted but ignored until implemented
    (always lists all — fail-first for default/false gate tests).
    """
    _ = include_all_scans
    rows = list(
        session.exec(
            select(ScanHistory)
            .where(ScanHistory.user_id == user_id)
            .order_by(ScanHistory.scan_date.desc())
        ).all()
    )

    by_cat: dict[str, list[dict[str, Any]]] = {k: [] for k in CANONICAL_CATEGORIES}
    unknown: list[dict[str, Any]] = []
    excluded_count = 0
    seen_ids: set[int] = set()

    for scan in rows:
        scan_id = int(getattr(scan, "scan_id", 0) or 0)
        if not scan_id or scan_id in seen_ids:
            continue
        seen_ids.add(scan_id)

        ingredients = getattr(scan, "ingredients_text", "") or ""
        no_verdict = scan_has_no_verdict(scan)
        allergy_hit = (not no_verdict) and allergy_or_sensitivity_hit(
            ingredients, allergies=allergies
        )
        if allergy_hit:
            excluded_count += 1

        identity = scan_identity_fields(scan, language=language)
        category = to_canonical_category(identity.get("category"))
        if category == "unknown":
            # Try keyword map once more from name blob.
            category = classify_product_category(
                f"{identity.get('brand', '')} {identity.get('product_name', '')}".strip()
                or identity.get("display_name", ""),
                ingredients_text=ingredients,
                stored_category=getattr(scan, "product_category", None),
            )

        display = identity.get("display_name") or build_display_name(
            brand=identity.get("brand"),
            product_name=identity.get("product_name"),
            custom_display_name=getattr(scan, "custom_display_name", None),
            category=category,
            ingredients_text=ingredients,
            language=language,
        )
        item = {
            "scan_id": scan_id,
            "display_name": display,
            "brand": identity.get("brand") or "",
            "last_scanned": _iso(getattr(scan, "scan_date", None)),
            "category": category,
            # PROMPT 55B — additive.
            "safety_score": int(getattr(scan, "safety_score", 0) or 0),
            "passed": (not no_verdict) and not scan_is_concerning(scan),
            "has_verdict": not no_verdict,
            "selectable": (not no_verdict) and not allergy_hit,
        }
        if category == "unknown" or category not in by_cat:
            item["category"] = "unknown"
            unknown.append(item)
        else:
            by_cat[category].append(item)

    return {
        "categories": by_cat,
        "unknown_category": unknown,
        # Deprecated (55B): only allergy hits, which are listed but not selectable.
        "excluded_count": excluded_count,
    }
