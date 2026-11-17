"""Eligibility + category grouping for /routine/from-products (PROMPT 27A/42A).

Eligibility reuses the mobile scan pass rule — invent no new thresholds.
Category mapping is deterministic (keyword map); model classification is a
last-resort hook that currently returns None (unknown).
PROMPT 42A: canonical keys are the official 8-category taxonomy.
"""

from __future__ import annotations

from typing import Any

from lib.services.ingredient_guidance import (
    BANNED_BRAND_NEEDLES,
    guidance_contains_banned_brand,
    guidance_for_category,
)
from lib.services.routine_taxonomy import (
    CANONICAL_CATEGORIES,
    REQUIRED_CORE_CATEGORIES,
    to_canonical_category,
)

# ---------------------------------------------------------------------------
# Eligibility — same rule as Flutter ScanAnalysisResult.isSafe /
# ScanHistoryItem.isSafe (lib/models/scan_analysis_result.dart).
# ---------------------------------------------------------------------------
SAFE_MIN_SAFETY_SCORE = 7  # from mobile isSafe (passed her scan)

ROUTINE_CATEGORIES: tuple[str, ...] = CANONICAL_CATEGORIES + ("unknown",)

REQUIRED_CORE: tuple[str, ...] = REQUIRED_CORE_CATEGORIES

CHAT_PREFILL_KEY = "routine_from_products_missing"

# Keyword map: category → needles (EN + AR). Longer / specific first via sorted match.
_CATEGORY_NEEDLES: tuple[tuple[str, tuple[str, ...]], ...] = (
    (
        "sun_care",
        (
            "sunscreen",
            "sun screen",
            "spf",
            "واقي شمس",
            "واقى شمس",
            "sunblock",
            "uv protection",
            "sun care",
        ),
    ),
    (
        "exfoliators",
        (
            "exfoliant",
            "exfoliating",
            "exfoliator",
            "peel",
            "scrubs",
            "scrub",
            "aha",
            "bha",
            "مقشر",
            "تقشير",
            "retinoid",
            "retinol",
            "tretinoin",
            "ريتينول",
        ),
    ),
    (
        "eye_care",
        (
            "eye cream",
            "eye serum",
            "eye care",
            "under eye",
            "كريم عين",
            "حول العين",
        ),
    ),
    (
        "cleansers_removers",
        (
            "cleanser",
            "cleansing",
            "remover",
            "make-up remover",
            "makeup remover",
            "face wash",
            "facial wash",
            "wash",
            "foam cleanser",
            "غسول",
            "منظف",
            "تنظيف",
            "مزيل مكياج",
        ),
    ),
    (
        "moisturizers_barrier",
        (
            "moisturizer",
            "moisturiser",
            "moisturizing",
            "barrier cream",
            "barrier care",
            "hydrating cream",
            "face cream",
            "مرطب",
            "كريم مرطب",
            "كريم وجه",
            "حاجز",
        ),
    ),
    (
        "toners_mists",
        (
            "toner",
            "toning",
            "mist",
            "face mist",
            "تونر",
            "تونيك",
            "رذاذ",
        ),
    ),
    (
        "serums_treatments",
        (
            "serum",
            "ampoule",
            "treatment",
            "active",
            "سيروم",
            "أمبول",
            "امبول",
            "علاج",
        ),
    ),
    (
        "masks_extras",
        (
            "mask",
            "sheet mask",
            "clay mask",
            "lip care",
            "lip balm",
            "spot patch",
            "pimple patch",
            "ماسك",
            "قناع",
            "عناية شفاه",
            "لصقات",
        ),
    ),
)

# When a name hits multiple categories, prefer this order (more specific first).
_CATEGORY_PRIORITY: tuple[str, ...] = (
    "sun_care",
    "exfoliators",
    "eye_care",
    "cleansers_removers",
    "toners_mists",
    "serums_treatments",
    "moisturizers_barrier",
    "masks_extras",
)


def scan_is_concerning(scan: Any) -> bool:
    """True when the scan would NOT pass mobile ``isSafe`` (did not pass her scan)."""
    if scan is None:
        return True
    score = int(getattr(scan, "safety_score", 0) or 0)
    skin_ok = bool(getattr(scan, "skin_type_compatibility", False))
    harmful = getattr(scan, "harmful_ingredients", None) or []
    if score < SAFE_MIN_SAFETY_SCORE:
        return True
    if not skin_ok:
        return True
    if isinstance(harmful, list) and len(harmful) > 0:
        return True
    return False


NO_VERDICT_ANALYSIS_SOURCES: tuple[str, ...] = ("identity_only",)


def _ingredients_blob_is_empty(ingredients_text: str | None) -> bool:
    """True when the stored text carries only PRODUCT:/BRAND:/INGREDIENTS: labels."""
    text = (ingredients_text or "").strip()
    if not text:
        return True
    body: list[str] = []
    for line in text.splitlines():
        stripped = line.strip()
        upper = stripped.upper()
        if upper.startswith(("PRODUCT:", "BRAND:")):
            continue
        if upper.startswith("INGREDIENTS:"):
            stripped = stripped.split(":", 1)[1].strip()
        if stripped:
            body.append(stripped)
    return not body


def scan_has_no_verdict(scan: Any) -> bool:
    """True when the scan carries no verdict at all (mirrors mobile ``noVerdict``).

    identity_only rows, or the empty pattern score 0 + no flags + no skin match
    (also score 0 with no ingredient text). Such products stay visible in the
    routine builder but are never selectable and never enter a routine.
    """
    if scan is None:
        return True
    source = str(getattr(scan, "analysis_source", None) or "").strip().lower()
    if source in NO_VERDICT_ANALYSIS_SOURCES:
        return True
    score = int(getattr(scan, "safety_score", 0) or 0)
    if score != 0:
        return False
    harmful = getattr(scan, "harmful_ingredients", None) or []
    if isinstance(harmful, list) and len(harmful) > 0:
        return False
    skin_ok = bool(getattr(scan, "skin_type_compatibility", False))
    if not skin_ok:
        return True
    return _ingredients_blob_is_empty(getattr(scan, "ingredients_text", None))


def allergy_or_sensitivity_hit(
    ingredients_text: str,
    *,
    allergies: list[str] | None = None,
) -> bool:
    """True if any declared allergy needle appears in the INCI / label text."""
    blob = (ingredients_text or "").casefold()
    if not blob:
        return False
    for raw in allergies or []:
        needle = str(raw or "").strip().casefold()
        if len(needle) < 3:
            continue
        if needle in blob:
            return True
    return False


def routine_exclusion_reason(
    scan: Any, *, allergies: list[str] | None = None
) -> str:
    """Why a scan cannot enter a routine: "no_verdict" | "allergy" | "" (eligible).

    PROMPT 55B: a red scan (``scan_is_concerning``) IS eligible for a routine —
    only no-verdict scans and declared-allergy hits are left out.
    """
    if scan_has_no_verdict(scan):
        return "no_verdict"
    if allergy_or_sensitivity_hit(
        getattr(scan, "ingredients_text", "") or "", allergies=allergies
    ):
        return "allergy"
    return ""


def _flag_names(scan: Any) -> list[str]:
    names: list[str] = []
    for item in getattr(scan, "harmful_ingredients", None) or []:
        if isinstance(item, dict):
            name = str(item.get("name") or item.get("id") or "").strip()
        else:
            name = str(item or "").strip()
        if name:
            names.append(name)
    return names


def routine_scan_facts(scan: Any) -> dict[str, Any]:
    """Additive per-product scan facts for the routine builder / prompt."""
    return {
        "safety_score": int(getattr(scan, "safety_score", 0) or 0),
        # "passed" is the single pass rule; red products are still routine-eligible.
        "passed": not scan_is_concerning(scan),
        "flags": _flag_names(scan),
    }


def classify_product_category(
    name: str,
    *,
    ingredients_text: str = "",
    stored_category: str | None = None,
) -> str:
    """Category source order: stored → keyword map → model → unknown."""
    stored_canon = to_canonical_category(stored_category)
    if stored_canon != "unknown":
        return stored_canon

    blob = f"{name or ''} {ingredients_text or ''}".casefold()
    hits: list[str] = []
    for cat, needles in _CATEGORY_NEEDLES:
        for needle in needles:
            if needle.casefold() in blob:
                hits.append(cat)
                break
    if hits:
        for preferred in _CATEGORY_PRIORITY:
            if preferred in hits:
                return preferred
        return hits[0]

    model_guess = classify_category_via_model(name, ingredients_text)
    if model_guess:
        canon = to_canonical_category(model_guess)
        if canon != "unknown":
            return canon
    return "unknown"


def classify_category_via_model(name: str, ingredients_text: str = "") -> str | None:
    """Last-resort model classification — unused for now (returns None → unknown).

    Kept as an explicit hook so PROMPT 27A's source order is complete without
    inventing Gemini calls in tests.
    """
    _ = (name, ingredients_text)
    return None


def when_for_category(category: str, name: str = "") -> list[str]:
    """Assign AM/PM slots. Sun care AM-only; exfoliators/retinoid PM-only."""
    cat = to_canonical_category(category)
    name_l = (name or "").casefold()
    if cat == "sun_care":
        return ["am"]
    if cat == "exfoliators":
        return ["pm"]
    if cat == "serums_treatments" and any(
        n in name_l for n in ("retinol", "retinoid", "tretinoin", "ريتينول")
    ):
        return ["pm"]
    if cat in {
        "cleansers_removers",
        "moisturizers_barrier",
        "toners_mists",
        "serums_treatments",
    }:
        return ["am", "pm"]
    if cat in {"masks_extras", "eye_care"}:
        return ["pm"]
    return ["am", "pm"]


def _missing_reason(
    key: str,
    *,
    arabic: bool,
    reason_code: str,
) -> str:
    # short missing-category copy keyed by reason_code.
    if reason_code == "left_out_by_scan":
        return (
            "عندكِ منتج في الفئة دي، بس نتيجة الفحص استبعدته من الروتين."
            if arabic
            else "You own a product in this category, but its scan left it out of the routine."
        )
    if reason_code == "maybe_unknown":
        return (
            "في منتجات لسه مش متصنّفة — ممكن تغطي الفئة دي."
            if arabic
            else "Some products are still unclassified — they may cover this category."
        )
    # none_owned
    reasons = {
        "cleansers_removers": (
            "مفيش غسول واضح ضمن المنتجات اللي عدّت فحصها.",
            "No clear cleanser among products that passed her scan.",
        ),
        "moisturizers_barrier": (
            "مفيش مرطب واضح ضمن المنتجات اللي عدّت فحصها.",
            "No clear moisturizer among products that passed her scan.",
        ),
        "sun_care": (
            "مفيش واقي شمس واضح ضمن المنتجات اللي عدّت فحصها.",
            "No clear sun care among products that passed her scan.",
        ),
    }
    pair = reasons.get(key, ("فئة ناقصة من الروتين.", "A routine category is missing."))
    return pair[0] if arabic else pair[1]


def _resolve_reason_code(
    *,
    left_out_ids: list[int],
    unknown_count: int,
) -> str:
    if left_out_ids:
        return "left_out_by_scan"
    if unknown_count > 0:
        return "maybe_unknown"
    return "none_owned"


def build_missing_entries(
    present_categories: set[str],
    *,
    unknown_count: int,
    language: str = "ar",
    skin_type: str = "unknown",
    concerns: list[str] | None = None,
    excluded_products: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    arabic = (language or "ar").lower().startswith("ar")
    excluded = list(excluded_products or [])
    present_canon = {to_canonical_category(k) for k in present_categories}
    missing: list[dict[str, Any]] = []
    for key in REQUIRED_CORE:
        if key in present_canon:
            continue
        left_out_ids = [
            int(p["id"])
            for p in excluded
            if to_canonical_category(p.get("category")) == key
            and int(p.get("id") or 0)
        ]
        reason_code = _resolve_reason_code(
            left_out_ids=left_out_ids,
            unknown_count=unknown_count,
        )
        uncertain = reason_code == "maybe_unknown"
        guidance = guidance_for_category(
            key, skin_type, concerns, language=language
        )
        # Strip any accidental brand needles (tests assert this).
        if guidance_contains_banned_brand(guidance):
            guidance = {
                **guidance,
                "look_for": [
                    item
                    for item in (guidance.get("look_for") or [])
                    if not any(
                        n in str(item).casefold() for n in BANNED_BRAND_NEEDLES
                    )
                ],
            }
        missing.append(
            {
                "key": key,
                "required": True,
                "reason_code": reason_code,
                "reason_short": _missing_reason(
                    key, arabic=arabic, reason_code=reason_code
                ),
                "left_out_ids": left_out_ids,
                "guidance": guidance,
                "uncertain": uncertain,
            }
        )
    return missing


def partition_owned_products(
    product_names: list[str],
    *,
    match_scan,  # Callable[[str], Any | None]
    allergies: list[str] | None = None,
    stored_category_for=None,  # Callable[[str, Any | None], str | None]
    include_all_scans: bool = False,
) -> dict[str, Any]:
    """Split owned product names into eligible / excluded / unscanned + categories.

    ``include_all_scans=False`` (default): pre-55B — exclude concerning /
    no-verdict / allergy. ``True``: 55B — red stays eligible.
    """
    eligible: list[dict[str, Any]] = []
    excluded_ids: list[int] = []
    excluded_products: list[dict[str, Any]] = []
    unscanned_names: list[str] = []

    for raw_name in product_names:
        name = (raw_name or "").strip()
        if not name:
            continue
        scan = match_scan(name)
        if scan is None:
            unscanned_names.append(name)
            continue
        scan_id = int(getattr(scan, "scan_id", 0) or 0)
        ingredients = getattr(scan, "ingredients_text", "") or ""
        stored = None
        if stored_category_for is not None:
            stored = stored_category_for(name, scan)
        elif getattr(scan, "product_category", None):
            stored = getattr(scan, "product_category", None)
        category = classify_product_category(
            name,
            ingredients_text=ingredients,
            stored_category=stored,
        )
        if include_all_scans:
            reason = routine_exclusion_reason(scan, allergies=allergies)
        elif scan_has_no_verdict(scan):
            reason = "no_verdict"
        elif allergy_or_sensitivity_hit(ingredients, allergies=allergies):
            reason = "allergy"
        elif scan_is_concerning(scan):
            reason = "concerning"
        else:
            reason = ""
        if reason:
            if scan_id:
                excluded_ids.append(scan_id)
                excluded_products.append(
                    {
                        "id": scan_id,
                        "name": name,
                        "category": category,
                        "reason": reason,
                    }
                )
            continue
        eligible.append(
            {
                "id": scan_id,
                "name": name,
                "when": when_for_category(category, name),
                "category": category,
                **routine_scan_facts(scan),
            }
        )

    by_cat: dict[str, list[dict[str, Any]]] = {k: [] for k in ROUTINE_CATEGORIES}
    for item in eligible:
        cat = item["category"]
        by_cat.setdefault(cat, []).append(
            {"id": item["id"], "name": item["name"], "when": list(item["when"])}
        )

    categories = [
        {"key": key, "products": products}
        for key, products in by_cat.items()
        if products
    ]
    present = {c["key"] for c in categories if c["key"] != "unknown"}
    unknown_count = len(by_cat.get("unknown") or [])

    return {
        "eligible": eligible,
        "eligible_names": [e["name"] for e in eligible],
        "excluded_ids": excluded_ids,
        "excluded_count": len(excluded_ids),
        "excluded_products": excluded_products,
        "unscanned_count": len(unscanned_names),
        "unscanned_names": unscanned_names,
        "categories": categories,
        "present_categories": present,
        "unknown_count": unknown_count,
    }
