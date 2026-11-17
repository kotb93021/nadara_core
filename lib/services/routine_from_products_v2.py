"""PROMPT 42A helpers for generate-by-ids, goal notes, personalization sources."""

from __future__ import annotations

import re
from typing import Any

from lib.services.owned_products_eligibility import (
    allergy_or_sensitivity_hit,
    classify_product_category,
    routine_exclusion_reason,
    routine_scan_facts,
    scan_has_no_verdict,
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


_GOAL_LABELS: dict[str, tuple[str, str]] = {
    "acne": ("مظهر الحبوب", "the look of breakouts"),
    "pigmentation": ("توحيد مظهر اللون", "a more even-looking tone"),
    "radiance": ("إشراق ألطف", "a softer glow"),
    "hydration": ("الترطيب", "hydration"),
    "oil_control": ("توازن اللمعان", "oil balance"),
    "sensitivity": ("الهدوء والراحة", "calm and comfort"),
    "fine_lines": ("مظهر الخطوط", "the look of fine lines"),
}

# Mobile builder goal ids (PROMPT 42B catalog) → server goal codes.
GOAL_ID_ALIASES: dict[str, str] = {
    "clearer_look": "acne",
    "even_tone": "pigmentation",
    "soft_glow": "radiance",
    "hydration": "hydration",
    "calm_comfort": "sensitivity",
    "barrier_support": "hydration",
    "barrier": "hydration",
    "oil_balance": "oil_control",
    "gentle_texture": "radiance",
}


def canonical_goal_codes(goals: list[str] | None) -> list[str]:
    """Selected goals (server codes or mobile ids) → known server codes, max 3."""
    out: list[str] = []
    for code in normalize_selected_goals(goals, max_select=8):
        canon = code if code in _GOAL_NOTES else GOAL_ID_ALIASES.get(code)
        if canon and canon not in out:
            out.append(canon)
    return out[:3]


def goal_labels_for(goals: list[str] | None, *, language: str = "en") -> list[str]:
    arabic = (language or "en").lower().startswith("ar")
    return [
        _GOAL_LABELS[c][0] if arabic else _GOAL_LABELS[c][1]
        for c in canonical_goal_codes(goals)
        if c in _GOAL_LABELS
    ]


def goal_notes_for(
    goals: list[str],
    *,
    language: str = "en",
) -> list[dict[str, str]]:
    """One localized note per known goal; unknown codes are skipped (never echoed)."""
    arabic = (language or "en").lower().startswith("ar")
    notes: list[dict[str, str]] = []
    for code in canonical_goal_codes(goals):
        pair = _GOAL_NOTES.get(code)
        if not pair:
            continue
        notes.append({"goal": code, "note": pair[0] if arabic else pair[1]})
    return notes


_ARABIC_LETTER = re.compile(r"[\u0600-\u06FF]")
_LATIN_WORD = re.compile(r"[A-Za-z]{3,}")


def text_matches_language(text: str, *, language: str) -> bool:
    """True when free text is written in the response language's script."""
    t = (text or "").strip()
    if not t:
        return False
    if (language or "en").lower().startswith("ar"):
        return bool(_ARABIC_LETTER.search(t))
    return not _ARABIC_LETTER.search(t) and bool(_LATIN_WORD.search(t))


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


def _partition_exclusion_reason(
    scan: Any,
    *,
    allergies: list[str] | None,
    include_all_scans: bool,
) -> str:
    """Exclusion reason under the 55D ``include_all_scans`` gate.

    False (default): pre-55B — concerning, no-verdict, or allergy.
    True: 55B — only no-verdict or allergy (red stays eligible).
    """
    if include_all_scans:
        return routine_exclusion_reason(scan, allergies=allergies)
    if scan_has_no_verdict(scan):
        return "no_verdict"
    if allergy_or_sensitivity_hit(
        getattr(scan, "ingredients_text", "") or "", allergies=allergies
    ):
        return "allergy"
    if scan_is_concerning(scan):
        return "concerning"
    return ""


def partition_owned_products_by_ids(
    scan_ids: list[int],
    *,
    scans_by_id: dict[int, Any],
    allergies: list[str] | None = None,
    language: str = "en",
    include_all_scans: bool = False,
) -> dict[str, Any]:
    """Eligibility partition keyed by selected scan ids (PROMPT 42A / 55D).

    ``include_all_scans=False``: pre-55B — exclude concerning / no-verdict /
    allergy. ``True``: 55B — red stays eligible via ``routine_exclusion_reason``.
    """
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
        reason = _partition_exclusion_reason(
            scan, allergies=allergies, include_all_scans=include_all_scans
        )
        if reason:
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
