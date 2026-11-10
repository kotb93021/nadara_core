"""PROMPT 42A helpers for generate-by-ids, goal notes, personalization sources."""

from __future__ import annotations

from typing import Any

from lib.services.owned_products_eligibility import (
    allergy_or_sensitivity_hit,
    classify_product_category,
    scan_is_concerning,
    when_for_category,
)
from lib.services.routine_goals import normalize_selected_goals
from lib.services.routine_taxonomy import CANONICAL_CATEGORIES, to_canonical_category
from lib.services.scan_display import scan_identity_fields

_GOAL_NOTES: dict[str, tuple[str, str]] = {
    # Offline review: docs/EXPERT_REVIEW.md (routine.goal_notes)
    "acne": (
        "الروتين بيركّز على تهدئة مظهر الحبوب من غير قسوة.",
        "The routine focuses on calming the look of breakouts without harsh steps.",
    ),
    "pigmentation": (
        "الخطوات بتدعم مظهر لون أكثر توازنًا مع حماية النهار.",
        "Steps support a more even-looking tone with daytime protection.",
    ),
    "radiance": (
        "الروتين بيساعد على مظهر إشراق ألطف عبر ترطيب ونظافة منتظمة.",
        "The routine supports a softer glow look through steady cleanse and moisture.",
    ),
    "hydration": (
        "الترطيب ثابت صباحًا ومساءً عشان الإحساس بالراحة.",
        "Hydration stays steady morning and night for a comfortable feel.",
    ),
    "oil_control": (
        "الخطوات بتخفّف الإحساس باللمعان من غير ما تنشّف البشرة.",
        "Steps ease the oily feel without stripping the skin.",
    ),
    "sensitivity": (
        "الروتين بيفضّل الهدوء ويقلّل المهيجات الواضحة.",
        "The routine prefers calm steps and fewer obvious irritants.",
    ),
    "fine_lines": (
        "العناية بتركّز على الترطيب والدعم اللطيف حول مظهر الخطوط.",
        "Care focuses on moisture and gentle support around the look of lines.",
    ),
}


def goal_notes_for(
    goals: list[str],
    *,
    language: str = "en",
) -> list[dict[str, str]]:
    arabic = (language or "en").lower().startswith("ar")
    notes: list[dict[str, str]] = []
    for code in normalize_selected_goals(goals):
        pair = _GOAL_NOTES.get(code)
        if not pair:
            text = (
                f"الروتين بيأخذ هدف «{code}» في الحسبان."
                if arabic
                else f"The routine keeps the «{code}» goal in mind."
            )
        else:
            text = pair[0] if arabic else pair[1]
        notes.append({"goal": code, "note": text})
    return notes


def personalized_from_sources(
    *,
    used_scan_history: bool,
    used_face_scan: bool,
    used_skin_type: bool,
    used_cycle: bool,
) -> list[str]:
    out: list[str] = []
    if used_scan_history:
        out.append("scan_history")
    if used_face_scan:
        out.append("face_scan")
    if used_skin_type:
        out.append("skin_type")
    if used_cycle:
        out.append("cycle")
    return out


def partition_owned_products_by_ids(
    scan_ids: list[int],
    *,
    scans_by_id: dict[int, Any],
    allergies: list[str] | None = None,
    language: str = "en",
) -> dict[str, Any]:
    """Eligibility partition keyed by selected scan ids (PROMPT 42A)."""
    eligible: list[dict[str, Any]] = []
    excluded_ids: list[int] = []
    excluded_products: list[dict[str, Any]] = []
    missing_ids: list[int] = []

    for raw_id in scan_ids:
        try:
            scan_id = int(raw_id)
        except (TypeError, ValueError):
            continue
        if scan_id <= 0:
            continue
        scan = scans_by_id.get(scan_id)
        if scan is None:
            missing_ids.append(scan_id)
            continue
        identity = scan_identity_fields(scan, language=language)
        name = identity.get("display_name") or f"scan#{scan_id}"
        ingredients = getattr(scan, "ingredients_text", "") or ""
        category = to_canonical_category(identity.get("category"))
        if category == "unknown":
            category = classify_product_category(
                name,
                ingredients_text=ingredients,
                stored_category=getattr(scan, "product_category", None),
            )
        if scan_is_concerning(scan) or allergy_or_sensitivity_hit(
            ingredients, allergies=allergies
        ):
            excluded_ids.append(scan_id)
            excluded_products.append(
                {"id": scan_id, "name": name, "category": category}
            )
            continue
        eligible.append(
            {
                "id": scan_id,
                "name": name,
                "when": when_for_category(category, name),
                "category": category,
            }
        )

    by_cat: dict[str, list[dict[str, Any]]] = {
        k: [] for k in list(CANONICAL_CATEGORIES) + ["unknown"]
    }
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
        "unscanned_count": len(missing_ids),
        "unscanned_names": [f"scan#{i}" for i in missing_ids],
        "missing_ids": missing_ids,
        "categories": categories,
        "present_categories": present,
        "unknown_count": unknown_count,
    }
