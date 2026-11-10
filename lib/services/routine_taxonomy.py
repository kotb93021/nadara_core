"""PROMPT 42A — official 8-category product taxonomy + legacy mapping.

Canonical keys are used for storage, candidates, missing, and generate.
Legacy short keys stay available for old-client response fields.
Wording: products "passed her scan" (avoid risk-free claims).
"""

from __future__ import annotations

from typing import Any

from sqlmodel import Session, select

# Official shelf taxonomy (PROMPT 42A).
CANONICAL_CATEGORIES: tuple[str, ...] = (
    "cleansers_removers",
    "toners_mists",
    "serums_treatments",
    "exfoliators",
    "moisturizers_barrier",
    "sun_care",
    "eye_care",
    "masks_extras",
)

PRODUCT_CATEGORY_VALUES: tuple[str, ...] = CANONICAL_CATEGORIES + ("unknown",)

# Legacy short keys (PROMPT 27A/30A) → canonical.
LEGACY_TO_CANONICAL: dict[str, str] = {
    "cleanser": "cleansers_removers",
    "toner": "toners_mists",
    "treatment": "serums_treatments",
    "exfoliant": "exfoliators",
    "moisturizer": "moisturizers_barrier",
    "sunscreen": "sun_care",
    "eye_care": "eye_care",
    "mask": "masks_extras",
    # Extras / aliases → masks_extras
    "lip_care": "masks_extras",
    "lip": "masks_extras",
    "spot_patch": "masks_extras",
    "spot_patches": "masks_extras",
    "extras": "masks_extras",
    "serum": "serums_treatments",
    "cream": "moisturizers_barrier",
    "lotion": "moisturizers_barrier",
    "spf": "sun_care",
    "sun_screen": "sun_care",
    "peel": "exfoliators",
    "eye": "eye_care",
    "eye_cream": "eye_care",
}

CANONICAL_TO_LEGACY: dict[str, str] = {
    "cleansers_removers": "cleanser",
    "toners_mists": "toner",
    "serums_treatments": "treatment",
    "exfoliators": "exfoliant",
    "moisturizers_barrier": "moisturizer",
    "sun_care": "sunscreen",
    "eye_care": "eye_care",
    "masks_extras": "mask",
    "unknown": "unknown",
}

REQUIRED_CORE_CATEGORIES: tuple[str, ...] = (
    "cleansers_removers",
    "moisturizers_barrier",
    "sun_care",
)


def _norm(value: str | None) -> str:
    return (value or "").strip().lower().replace(" ", "_").replace("-", "_")


def to_canonical_category(value: str | None) -> str:
    """Map any stored / model / legacy label onto the official enum."""
    raw = _norm(value)
    if not raw or raw == "general":
        return "unknown"
    if raw in CANONICAL_CATEGORIES:
        return raw
    if raw in LEGACY_TO_CANONICAL:
        return LEGACY_TO_CANONICAL[raw]
    return "unknown"


def to_legacy_category(value: str | None) -> str:
    """Map canonical (or already-legacy) keys back to short legacy keys."""
    raw = _norm(value)
    if raw in CANONICAL_TO_LEGACY:
        return CANONICAL_TO_LEGACY[raw]
    if raw in LEGACY_TO_CANONICAL:
        return raw  # already legacy short key
    return "unknown"


def coerce_product_category(value: str | None) -> str:
    """Public coerce used by scan schema — returns canonical or unknown."""
    return to_canonical_category(value)


def backfill_scan_product_categories(session: Session) -> int:
    """Idempotent: rewrite legacy short keys on ScanHistory.product_category.

    Returns number of rows updated. Leaves NULL / already-canonical alone.
    """
    from models import ScanHistory

    rows = session.exec(
        select(ScanHistory).where(ScanHistory.product_category.is_not(None))  # type: ignore[attr-defined]
    ).all()
    updated = 0
    for row in rows:
        stored = (row.product_category or "").strip()
        if not stored:
            continue
        norm = _norm(stored)
        if norm not in LEGACY_TO_CANONICAL:
            continue
        canonical = LEGACY_TO_CANONICAL[norm]
        if stored == canonical:
            continue
        row.product_category = canonical
        session.add(row)
        updated += 1
    if updated:
        session.commit()
    return updated


def legacy_categories_payload(
    categories: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Duplicate category groups under legacy short keys for old clients."""
    out: list[dict[str, Any]] = []
    for group in categories:
        key = to_legacy_category(group.get("key"))
        out.append({**group, "key": key})
    return out
