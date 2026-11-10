"""PROMPT 41B — scan history titles: Brand + ProductName, never ingredients."""

from __future__ import annotations

from typing import Any

from ai_service import PRODUCT_CATEGORY_VALUES, coerce_product_category
from lib.services.owned_products_eligibility import classify_product_category

_CATEGORY_LABELS: dict[str, dict[str, str]] = {
    "cleansers_removers": {"en": "cleanser", "ar": "غسول"},
    "toners_mists": {"en": "toner", "ar": "تونر"},
    "serums_treatments": {"en": "serum", "ar": "سيروم"},
    "moisturizers_barrier": {"en": "moisturizer", "ar": "مرطب"},
    "sun_care": {"en": "sunscreen", "ar": "واقي شمس"},
    "exfoliators": {"en": "exfoliant", "ar": "مقشر"},
    "masks_extras": {"en": "mask", "ar": "ماسك"},
    "eye_care": {"en": "eye care", "ar": "كريم عين"},
    "unknown": {"en": "product", "ar": "منتج"},
    # Legacy short keys (old clients / fixtures) — same labels.
    "cleanser": {"en": "cleanser", "ar": "غسول"},
    "toner": {"en": "toner", "ar": "تونر"},
    "treatment": {"en": "serum", "ar": "سيروم"},
    "moisturizer": {"en": "moisturizer", "ar": "مرطب"},
    "sunscreen": {"en": "sunscreen", "ar": "واقي شمس"},
    "exfoliant": {"en": "exfoliant", "ar": "مقشر"},
    "mask": {"en": "mask", "ar": "ماسك"},
}


def normalize_lang(language: str | None) -> str:
    raw = (language or "ar").strip().lower()
    return "en" if raw.startswith("en") else "ar"


def category_label(category: str | None, language: str | None) -> str:
    cat = coerce_product_category(category)
    lang = normalize_lang(language)
    return _CATEGORY_LABELS.get(cat, _CATEGORY_LABELS["unknown"])[lang]


def unnamed_product_label(category: str | None, language: str | None) -> str:
    lang = normalize_lang(language)
    label = category_label(category, lang)
    if lang == "en":
        # "Unnamed cleanser" / "Unnamed product"
        return f"Unnamed {label}"
    # Arabic: "<category> بدون اسم"
    return f"{label} بدون اسم"


def parse_brand_and_name_from_ingredients(ingredients_text: str) -> tuple[str, str]:
    brand = ""
    name = ""
    for line in (ingredients_text or "").splitlines():
        upper = line.upper()
        if upper.startswith("PRODUCT:"):
            name = line.split(":", 1)[1].strip()
        elif upper.startswith("BRAND:"):
            brand = line.split(":", 1)[1].strip()
    return brand, name


def lookslike_ingredient_token(text: str) -> bool:
    """Heuristic: bare INCI-ish tokens must never become the history title."""
    t = (text or "").strip()
    if not t:
        return False
    # PRODUCT:/BRAND: headers are names, not ingredients.
    if t.upper().startswith("PRODUCT:") or t.upper().startswith("BRAND:"):
        return False
    # Multi-word retail names are fine.
    if " " in t and len(t) <= 60:
        return False
    # Single long camel/chemical-looking token (e.g. Niacinamide, Aqua).
    if "," in t:
        return True
    if len(t) >= 3 and t.replace("-", "").replace(" ", "").isalpha():
        # Short brand-like words (CeraVe style with capitals mid-word) keep.
        if any(ch.isupper() for ch in t[1:]) and any(ch.islower() for ch in t):
            return False
        return True
    return False


def build_display_name(
    *,
    brand: str | None,
    product_name: str | None,
    custom_display_name: str | None = None,
    category: str | None = None,
    ingredients_text: str = "",
    language: str | None = "en",
) -> str:
    custom = (custom_display_name or "").strip()
    if custom:
        return custom[:80]

    b = (brand or "").strip()
    n = (product_name or "").strip()
    if not b and not n:
        pb, pn = parse_brand_and_name_from_ingredients(ingredients_text)
        b, n = pb, pn

    # Never fall through to a raw ingredient token.
    if n and lookslike_ingredient_token(n) and not b:
        n = ""
    if b and lookslike_ingredient_token(b) and not n:
        b = ""

    if b and n:
        title = f"{b} {n}".strip()
        return title[:80]
    if n:
        return n[:80]
    if b:
        return b[:80]

    cat = coerce_product_category(category) if category else "unknown"
    if cat == "unknown" and ingredients_text:
        inferred = classify_product_category("", ingredients_text=ingredients_text)
        cat = coerce_product_category(inferred)
    return unnamed_product_label(cat, language)


def resolve_scan_category(
    *,
    product_category: str | None,
    brand: str = "",
    product_name: str = "",
    ingredients_text: str = "",
) -> str:
    if product_category:
        coerced = coerce_product_category(product_category)
        if coerced != "unknown":
            return coerced
    inferred = classify_product_category(
        f"{brand} {product_name}".strip(),
        ingredients_text=ingredients_text,
        stored_category=None,
    )
    return coerce_product_category(inferred)


def scan_identity_fields(scan: Any, *, language: str | None = "en") -> dict[str, str]:
    """Additive fields for history list/detail (PROMPT 41B)."""
    brand = (getattr(scan, "product_brand", None) or "").strip()
    name = (getattr(scan, "product_name", None) or "").strip()
    custom = (getattr(scan, "custom_display_name", None) or "").strip()
    ingredients = getattr(scan, "ingredients_text", "") or ""
    if not brand and not name:
        brand, name = parse_brand_and_name_from_ingredients(ingredients)
    category = resolve_scan_category(
        product_category=getattr(scan, "product_category", None),
        brand=brand,
        product_name=name,
        ingredients_text=ingredients,
    )
    display = build_display_name(
        brand=brand,
        product_name=name,
        custom_display_name=custom,
        category=category,
        ingredients_text=ingredients,
        language=language,
    )
    return {
        "brand": brand,
        "product_name": name,
        "display_name": display,
        "category": category,
        "product_label": display,  # keep old field aligned with new title rules
    }


# Re-export for tests / callers that already import the tuple.
__all__ = [
    "PRODUCT_CATEGORY_VALUES",
    "build_display_name",
    "category_label",
    "normalize_lang",
    "parse_brand_and_name_from_ingredients",
    "resolve_scan_category",
    "scan_identity_fields",
    "unnamed_product_label",
]
