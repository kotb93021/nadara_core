"""SCAN-1 MAIN Part 1 — structured product identity from Vision OCR."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Literal

BrandConfidence = Literal["none", "low", "medium", "high"]
CategoryConfidence = Literal["none", "low", "medium", "high"]
ImageQuality = Literal["ok", "blurry", "not_a_product"]
ClaimKind = Literal["active", "free_from", "percentage", "other"]

# New identity categories (Part 1). Legacy clients get map_category_for_legacy_clients.
IDENTITY_CATEGORIES: frozenset[str] = frozenset(
    {
        "cleanser",
        "toner",
        "serum",
        "moisturizer",
        "sunscreen",
        "mask",
        "exfoliant",
        "eye_care",
        "lip_care",
        "treatment",
        "hair_care",
        "body_care",
        "oil",
        "soap",
        "other",
    }
)

IDENTITY_PROMPT_RULES = """
You are reading a photo of a cosmetic / skincare product package.
The brand is the brand printed ON the product pack itself.
IGNORE shop signs, shelf labels, banners, wall logos, hands, and backgrounds
(example: bottles of brand "Tersus" in front of an "ERA" shop sign must never
become brand "ERA").
Tilted, hand-held, outdoor, dim, or partly cropped photos are NORMAL and must
not be rejected for that reason alone.
Set image_quality to something other than ok ONLY when neither brand nor
product name is readable.
Count distinct_product_count as the number of DIFFERENT products in the photo;
identical copies of one product count once.
Copy claims only from text printed on the pack (never invent ingredients).
""".strip()

# Keyword map: identity category → needles (AR/EN). Longer needles matched first.
_CATEGORY_KEYWORDS: tuple[tuple[str, tuple[str, ...]], ...] = (
    (
        "sunscreen",
        ("واقي شمس", "sunscreen", "sunblock", "spf", "uvmune", "anthelios"),
    ),
    (
        "exfoliant",
        ("مقشر", "exfoliant", "exfoliating", "peel", "aha", "bha", "salicylic"),
    ),
    (
        "eye_care",
        ("كريم عين", "eye cream", "eye serum", "under eye", "eye care"),
    ),
    (
        "lip_care",
        ("lip balm", "lip care", "lip mask", "مرطب شفايف"),
    ),
    (
        "hair_care",
        ("شامبو", "shampoo", "conditioner", "hair mask", "hair care"),
    ),
    (
        "soap",
        ("صابون", "soap", "bar soap"),
    ),
    (
        "oil",
        ("زيت", "essential oil", "face oil", "coconut oil", "oil"),
    ),
    (
        "serum",
        ("سيروم", "serum"),
    ),
    (
        "toner",
        ("تونر", "toner", "mist"),
    ),
    (
        "cleanser",
        ("غسول", "cleanser", "cleansing", "wash", "facial cleanser"),
    ),
    (
        "moisturizer",
        ("مرطب", "moisturizer", "moisturiser", "cream", "gel cream", "كريم"),
    ),
    (
        "mask",
        ("ماسك", "mask", "sheet mask"),
    ),
    (
        "body_care",
        ("body lotion", "body cream", "body wash", "لوشن جسم"),
    ),
    (
        "treatment",
        ("treatment", "ampoule", "spot"),
    ),
)

_LEGACY_MAP: dict[str, str] = {
    "cleanser": "cleansers_removers",
    "toner": "toners_mists",
    "serum": "serums_treatments",
    "moisturizer": "moisturizers_barrier",
    "sunscreen": "sun_care",
    "mask": "masks_extras",
    "exfoliant": "exfoliators",
    "eye_care": "eye_care",
    "lip_care": "masks_extras",
    "treatment": "serums_treatments",
    "hair_care": "unknown",
    "body_care": "unknown",
    "oil": "unknown",
    "soap": "unknown",
    "other": "unknown",
}


@dataclass
class ProductClaim:
    kind: ClaimKind
    text: str


@dataclass
class ProductIdentity:
    brand_name: str = ""
    brand_name_alt_script: str = ""
    brand_confidence: BrandConfidence = "none"
    product_name: str = ""
    product_name_alt_script: str = ""
    variant: str = ""
    product_category: str | None = None
    category_confidence: CategoryConfidence = "none"
    distinct_product_count: int = 1
    is_back_label_with_ingredients: bool = False
    extracted_inci_text: str = ""
    barcode_digits: str | None = None
    claims: list[ProductClaim] = field(default_factory=list)
    image_quality: ImageQuality = "ok"
    category_source: str | None = None


def needs_single_product(identity: ProductIdentity) -> bool:
    return int(identity.distinct_product_count or 0) >= 2


def is_unreadable(identity: ProductIdentity) -> bool:
    """Retake-unreadable only when neither brand nor product name is readable."""
    brand = (identity.brand_name or "").strip()
    name = (identity.product_name or "").strip()
    return not (brand or name)


def _keyword_category(blob: str) -> str | None:
    text = (blob or "").strip().lower()
    if not text:
        return None
    for cat, needles in _CATEGORY_KEYWORDS:
        for needle in sorted(needles, key=len, reverse=True):
            if needle.lower() in text:
                return cat
    return None


def resolve_category_chain(
    identity: ProductIdentity,
    ingredient_list: str | None = None,
) -> tuple[str | None, str]:
    """Deterministic category chain; null never blocks the scan."""
    conf = (identity.category_confidence or "none").lower()
    model_cat = (identity.product_category or "").strip().lower() or None
    if model_cat in IDENTITY_CATEGORIES and conf in {"medium", "high"}:
        return model_cat, "model"

    blob = " ".join(
        part
        for part in (
            identity.product_name,
            identity.product_name_alt_script,
            identity.variant,
            identity.brand_name,
        )
        if part
    )
    kw = _keyword_category(blob)
    if kw:
        return kw, "keyword"

    if ingredient_list and conf in {"low", "none"}:
        # Very light inference: acids → exfoliant; otherwise unresolved.
        low = ingredient_list.lower()
        if any(
            tok in low
            for tok in (
                "salicylic",
                "glycolic",
                "lactic",
                "aha",
                "bha",
            )
        ):
            return "exfoliant", "ingredient_inference"

    return None, "unresolved"


def map_category_for_legacy_clients(category: str | None) -> str:
    if not category:
        return "unknown"
    key = category.strip().lower()
    if key in _LEGACY_MAP:
        return _LEGACY_MAP[key]
    # Already a legacy taxonomy value?
    return key if key else "unknown"


def extract_identity_prompt() -> str:
    return IDENTITY_PROMPT_RULES
