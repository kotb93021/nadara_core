"""PROMPT 43A/46/46C — deterministic face-scan CARE course builder (no model call).

Care course = كورس عناية. Never treat/cure/علاجي or آمن/"safe".
User-visible strings must NOT contain TODO(expert-review); see docs/EXPERT_REVIEW.md.
User-visible strings must NOT contain raw category/concern codes (PROMPT 46C).
Arabic copy is Egyptian feminine; write «بشرتك» without kasra.
"""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any

from lib.services.concern_normalize import normalize_concern, normalize_concerns
from lib.services.display_labels import category_label, concern_label
from lib.services.ingredient_guidance import guidance_for_category
from lib.services.routine_taxonomy import CANONICAL_CATEGORIES

# Concern codes derived from face-scan findings (NOT product categories).
CONCERN_CODES: tuple[str, ...] = (
    "acne",
    "pigmentation",
    "dullness",
    "dryness",
    "oiliness",
    "sensitivity",
    "texture",
    "barrier",
    "redness",
    "dark_circles",
    "fine_lines",
)

_BUILDER_EXTRA: dict[str, str] = {
    "barrier": "barrier",
    "tightness": "barrier",
    "flaky": "barrier",
    "blemishes": "acne",
    "breakouts": "acne",
    "dark_spots": "pigmentation",
    "uneven_tone": "pigmentation",
    "radiance": "dullness",
    "glow": "dullness",
    "roughness": "texture",
    "aging": "fine_lines",
}

_CONCERN_TO_CATEGORY: dict[str, str] = {
    "acne": "serums_treatments",
    "pigmentation": "serums_treatments",
    "dullness": "serums_treatments",
    "dryness": "moisturizers_barrier",
    "oiliness": "cleansers_removers",
    "sensitivity": "moisturizers_barrier",
    "redness": "moisturizers_barrier",
    "texture": "exfoliators",
    "barrier": "moisturizers_barrier",
    "dark_circles": "eye_care",
    "fine_lines": "serums_treatments",
}

# Categories that typically carry stronger actives — never same week (PROMPT 46C).
_STRONG_CATEGORIES: frozenset[str] = frozenset(
    {"serums_treatments", "exfoliators"}
)

# Short reason copy keyed by concern. Reviewed offline — see docs/EXPERT_REVIEW.md.
_REASON: dict[str, dict[str, str]] = {
    "acne": {
        "en": "Your face scan pointed to breakout-prone areas, so this step supports a clearer look.",
        "ar": "مسح الوجه أشار لمناطق عرضة للحبوب، فالخطوة دي بتدعم مظهر أصفا.",
    },
    "pigmentation": {
        "en": "Tone unevenness in the scan steers this category toward evening the look of dark spots.",
        "ar": "عدم تساوي اللون في المسح يوجّه الفئة دي نحو مظهر أهدأ للبقع.",
    },
    "dullness": {
        "en": "Softer glow scores mean this category helps bring back a fresher look.",
        "ar": "درجات الإشراق الأضعف تعني إن الفئة دي تساعد على مظهر أنضر.",
    },
    "dryness": {
        "en": "Comfort looked low, so richer moisture is a focus for steadier softness.",
        "ar": "الراحة كانت منخفضة، فترطيب أغنى تركيز لتثبيت الليونة.",
    },
    "oiliness": {
        "en": "Shine cues guide cleansing toward a lighter midday feel.",
        "ar": "إشارات اللمعان توجّه التنظيف نحو إحساس أخف في منتصف اليوم.",
    },
    "sensitivity": {
        "en": "Reactive-skin cues keep this category gentle and simple.",
        "ar": "إشارات الحساسية تخلي الفئة دي لطيفة وبسيطة.",
    },
    "texture": {
        "en": "Rough-feel cues suggest spaced, gentle refining — never every night at once.",
        "ar": "إشارات الملمس تقترح تقشير لطيف متباعد — مش كل ليلة دفعة واحدة.",
    },
    "barrier": {
        "en": "Comfort-seal cues are the priority so skin feels calmer day to day.",
        "ar": "راحة الحاجز أولوية عشان البشرة تحس بهدوء يوم ورا يوم.",
    },
    "redness": {
        "en": "Flush cues keep this category gentle and simple.",
        "ar": "إشارات الاحمرار تخلي الفئة دي لطيفة وبسيطة.",
    },
    "dark_circles": {
        "en": "Under-eye cues steer this step toward a softer eye-area look.",
        "ar": "إشارات الهالات توجّه الخطوة دي نحو مظهر ألطف حول العين.",
    },
    "fine_lines": {
        "en": "Fine-line cues keep this category supportive and never aggressive.",
        "ar": "إشارات الخطوط الدقيقة تخلي الفئة دي داعمة من غير قسوة.",
    },
}

_TITLES = {
    "care": {
        "en": "Care course",
        "ar": "كورس عناية",
    },
    "maintenance": {
        "en": "Maintenance care course",
        "ar": "كورس عناية للمحافظة",
    },
}


def parse_overall_score(raw: Any) -> Decimal | None:
    """Parse score as Decimal rounded to 1 decimal place; None if missing/invalid."""
    if raw is None:
        return None
    if isinstance(raw, str) and not raw.strip():
        return None
    try:
        value = Decimal(str(raw).strip())
    except (InvalidOperation, ValueError, TypeError):
        return None
    return value.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)


def course_type_for_score(raw: Any) -> str:
    """score < 9.0 → care; 9.0–10 → maintenance. Missing → care."""
    score = parse_overall_score(raw)
    if score is None:
        return "care"
    if score < Decimal("9.0"):
        return "care"
    return "maintenance"


def course_types_for_score(overall_score: Any) -> tuple[str, ...]:
    return (course_type_for_score(overall_score),)


def normalize_issue_codes(issue_codes: list[str] | None) -> list[str]:
    """Normalize via data/concern_aliases.json (+ builder-only extras)."""
    out: list[str] = []
    seen: set[str] = set()
    for raw in issue_codes or []:
        key = str(raw or "").strip().lower().replace(" ", "_").replace("-", "_")
        concern = normalize_concern(raw) or _BUILDER_EXTRA.get(key)
        if concern is None and key in CONCERN_CODES:
            concern = key
        if concern is None or concern in seen:
            continue
        seen.add(concern)
        out.append(concern)
    if not out:
        for code in normalize_concerns(list(issue_codes or [])):
            if code not in seen:
                seen.add(code)
                out.append(code)
    return out


def _lang(language: str | None) -> str:
    return "ar" if str(language or "en").lower().startswith("ar") else "en"


def _is_sensitive(sensitivity: str | None) -> bool:
    s = str(sensitivity or "").strip().lower()
    return s in {"high", "medium", "sensitive", "مرتفعة", "متوسطة"}


def _duration_days(
    course_type: str, *, overall_score: Decimal | None, findings: list[str]
) -> int:
    # Duration choices — expert review: docs/EXPERT_REVIEW.md care_course.duration
    if course_type == "maintenance":
        return 28
    score = overall_score if overall_score is not None else Decimal("5.0")
    severe = score <= Decimal("5.0") or len(findings) >= 3
    return 56 if severe else 42


def _pick_concerns(
    findings: list[str],
    *,
    overall_score: Decimal | None,
    course_type: str,
) -> list[str]:
    picks = list(findings)
    score = overall_score if overall_score is not None else Decimal("5.0")
    if score < Decimal("7.0") and "dullness" not in picks:
        picks.append("dullness")
    if score <= Decimal("5.0") and "barrier" not in picks:
        picks.append("barrier")
    if course_type == "maintenance" and not picks:
        picks = ["barrier", "dullness"]
    if not picks:
        picks = ["dullness"]
    if len(picks) == 1 and course_type != "maintenance":
        companion = "barrier" if picks[0] != "barrier" else "dullness"
        picks.append(companion)
    return picks[:4]


def _look_for_bullets(
    category: str,
    *,
    skin_type: str | None,
    concern: str,
    language: str,
) -> list[str]:
    g = guidance_for_category(
        category,
        skin_type or "unknown",
        [concern],
        language=language,
    )
    bullets: list[str] = []
    for item in g.get("look_for") or []:
        if isinstance(item, dict):
            label = str(item.get("ingredient_type") or "").strip()
            why = str(item.get("why") or "").strip()
            text = f"{label} — {why}" if label and why else (label or why)
        else:
            text = str(item).strip()
        if text and text not in bullets:
            bullets.append(text)
        if len(bullets) >= 4:
            break
    if len(bullets) < 2:
        if language.startswith("ar"):
            bullets.extend(
                [
                    "مكوّنات واضحة على العبوة تقدري تفحصيها.",
                    "قوام يناسب بشرتك من غير إحساس ثقل زيادة.",
                ]
            )
        else:
            bullets.extend(
                [
                    "Clear on-pack ingredients you can scan.",
                    "A texture that feels comfortable on your skin.",
                ]
            )
    return bullets[:5]


def _focus_items(
    concerns: list[str],
    *,
    language: str,
    skin_type: str | None,
    duration_days: int,
) -> list[dict[str, Any]]:
    lang = _lang(language)
    items: list[dict[str, Any]] = []
    for concern in concerns:
        category = _CONCERN_TO_CATEGORY.get(concern, "moisturizers_barrier")
        if category not in CANONICAL_CATEGORIES:
            category = "moisturizers_barrier"
        reason = _REASON.get(concern, {}).get(lang) or _REASON["dullness"][lang]
        items.append(
            {
                "category": category,
                "category_label": category_label(category, lang),
                "concern": concern,
                "concern_label": concern_label(concern, lang),
                "reason": reason,
                "look_for": _look_for_bullets(
                    category,
                    skin_type=skin_type,
                    concern=concern,
                    language=lang,
                ),
                "duration_days": int(duration_days),
            }
        )
    return items


def _is_strong_focus(item: dict[str, Any]) -> bool:
    return str(item.get("category") or "") in _STRONG_CATEGORIES


def _focus_week_copy(
    *,
    lang: str,
    focus: dict[str, Any],
    variant: str,
) -> tuple[str, list[str]]:
    """Varied week title/bullets using display labels only (no raw codes)."""
    cat_l = str(focus.get("category_label") or category_label(focus.get("category"), lang))
    con_l = str(focus.get("concern_label") or concern_label(focus.get("concern"), lang))
    if lang == "ar":
        if variant == "intro":
            return (
                f"ابدئي خطوة {cat_l}",
                [
                    f"جرّبي منتج واحد من {cat_l} عشان {con_l}.",
                    "اختبري على مساحة صغيرة يوم أو اتنين قبل ما تعمّميه.",
                ],
            )
        if variant == "patch":
            return (
                f"اختبار لطيف لـ {con_l}",
                [
                    f"كمّلي مع {cat_l} بروّق — مفيش منتج تاني جديد الأسبوع ده.",
                    "لو حسّيتي بلسعة مستمرة، وقّفي وارجعي للغسول والمرطب.",
                ],
            )
        if variant == "space":
            return (
                "باعدي بين النشطات",
                [
                    "الأسبوع ده ثبّتي الغسول والمرطب وواقي الشمس بس.",
                    "سيبي مسافة قبل أي سيروم أو تقشير جديد.",
                ],
            )
        # reinforce
        return (
            f"ثبّتي عناية {con_l}",
            [
                f"لو {cat_l} ارتاحتي معاه، كمّلي بنفس الإيقاع.",
                "متزوديش نشط تاني في نفس الأسبوع.",
            ],
        )
    # English
    if variant == "intro":
        return (
            f"Add {cat_l}",
            [
                f"Try one product from {cat_l} for {con_l}.",
                "Patch-test on a small area for a day or two before full use.",
            ],
        )
    if variant == "patch":
        return (
            f"Ease into {con_l}",
            [
                f"Stay with {cat_l} only — no second new product this week.",
                "If stinging lasts, pause and return to cleanser and moisturizer.",
            ],
        )
    if variant == "space":
        return (
            "Space strong actives",
            [
                "Keep cleanser, moisturizer, and sun care steady this week.",
                "Leave a gap before adding another serum or exfoliant.",
            ],
        )
    return (
        f"Steady {con_l} care",
        [
            f"If {cat_l} feels comfortable, keep the same rhythm.",
            "Do not stack another strong active in the same week.",
        ],
    )


def _weekly_outline(
    *,
    weeks: int,
    focus_items: list[dict[str, Any]],
    language: str,
) -> list[dict[str, Any]]:
    """Varied 8-week-style outline; no duplicate title+bullets (PROMPT 46C)."""
    lang = _lang(language)
    weeks = max(4, int(weeks))
    labels = [str(f.get("concern_label") or "").strip() for f in focus_items]
    labels = [l for l in labels if l]
    hint = ", ".join(labels[:3]) if labels else (
        "your focus areas" if lang == "en" else "نقاط تركيزك"
    )

    # Build an ordered plan of week kinds respecting strong-active spacing.
    plan_slots: list[tuple[str, dict[str, Any] | None, str]] = []
    plan_slots.append(("adapt", None, "adapt"))
    prev_strong = False
    for i, focus in enumerate(focus_items):
        strong = _is_strong_focus(focus)
        if prev_strong and strong:
            plan_slots.append(("space", None, "space"))
        plan_slots.append(("focus", focus, "intro" if i == 0 else "reinforce"))
        if i == 0 and len(focus_items) <= 3:
            plan_slots.append(("focus", focus, "patch"))
        prev_strong = strong

    # Mid comfort after roughly half the focus work.
    mid_at = max(2, min(len(plan_slots), 1 + (len(plan_slots) // 2)))
    plan_slots.insert(mid_at, ("comfort", None, "comfort"))

    # Trim / pad to weeks-1 content weeks, then rescan.
    content_needed = weeks - 1
    while len(plan_slots) > content_needed:
        # Drop duplicate reinforce/patch from the end first.
        dropped = False
        for idx in range(len(plan_slots) - 1, 0, -1):
            kind, _, variant = plan_slots[idx]
            if kind == "focus" and variant in {"reinforce", "patch"}:
                plan_slots.pop(idx)
                dropped = True
                break
        if not dropped:
            plan_slots.pop()
    pad_i = 0
    while len(plan_slots) < content_needed:
        # Pad with alternating gentle copy so weeks stay unique.
        if focus_items:
            focus = focus_items[pad_i % len(focus_items)]
            variant = "patch" if pad_i % 2 == 0 else "reinforce"
            plan_slots.append(("focus", focus, variant))
            pad_i += 1
        else:
            plan_slots.append(("adapt", None, "adapt"))

    out: list[dict[str, Any]] = []
    seen_pairs: set[tuple[str, tuple[str, ...]]] = set()

    def _append(week: int, title: str, bullets: list[str]) -> None:
        key = (title, tuple(bullets))
        # Guarantee uniqueness — nudge title if collision.
        n = 1
        unique_title = title
        while key in seen_pairs:
            n += 1
            unique_title = f"{title} ({n})" if lang == "en" else f"{title} — {n}"
            key = (unique_title, tuple(bullets))
        seen_pairs.add(key)
        out.append({"week": week, "title": unique_title, "bullets": bullets})

    for w, (kind, focus, variant) in enumerate(plan_slots[:content_needed], start=1):
        if kind == "adapt":
            title = (
                "Gentle adaptation"
                if lang == "en"
                else "تأقلم هادي"
            )
            bullets = (
                [
                    "Keep cleanser, moisturizer, and sun care steady.",
                    "Notice comfort before adding anything new.",
                ]
                if lang == "en"
                else [
                    "ثبّتي الغسول والمرطب وواقي الشمس.",
                    "راقبي راحة بشرتك قبل أي خطوة جديدة.",
                ]
            )
        elif kind == "comfort":
            title = "Comfort check-in" if lang == "en" else "مراجعة الراحة"
            bullets = (
                [
                    "If irritation shows up, reduce or pause the newest step.",
                    "Return to cleanser, moisturizer, and sun care until calm.",
                ]
                if lang == "en"
                else [
                    "لو ظهر تهيّج، قلّلي أو وقّفي آخر خطوة زدتيها.",
                    "ارجعي للغسول والمرطب وواقي الشمس لحد ما تهدى بشرتك.",
                ]
            )
        elif kind == "space":
            title, bullets = _focus_week_copy(
                lang=lang, focus=focus_items[0], variant="space"
            )
        else:
            assert focus is not None
            title, bullets = _focus_week_copy(lang=lang, focus=focus, variant=variant)
        _append(w, title, bullets)

    # Last week = re-scan
    title = "Re-scan checkpoint" if lang == "en" else "نقطة إعادة المسح"
    bullets = (
        [
            "Review what felt comfortable this course.",
            f"Re-scan your face and compare: {hint}.",
        ]
        if lang == "en"
        else [
            "راجعي إيه اللي حسّيتي براحته في الكورس.",
            f"أعيدي مسح الوجه وقارني: {hint}.",
        ]
    )
    _append(weeks, title, bullets)
    return out


def _cautions(
    *,
    language: str,
    overall_score: Decimal | None,
    findings: list[str],
    sensitive: bool,
) -> list[str]:
    lang = _lang(language)
    if lang == "ar":
        out = [
            "خدي الريتينويد والأحماض بهدوء — نشط جديد واحد في المرة، ووقّفي لو اللسعة استمرت.",
            "لو حامل أو مرضعة، تجنّبي النشطات القوية واسألي أخصائيتك إيه المناسب.",
        ]
    else:
        out = [
            "Introduce retinoids and acids slowly — one new active at a time; pause if sting lasts.",
            "If pregnant or nursing, skip strong actives and ask your clinician what fits.",
        ]
    score = overall_score if overall_score is not None else Decimal("5.0")
    severe = score <= Decimal("5.0") or (sensitive and len(findings) >= 3) or (
        "sensitivity" in findings and score <= Decimal("6.0")
    )
    if severe:
        out.append(
            "Findings look intense or lasting — see a dermatologist for personal guidance."
            if lang == "en"
            else "الإشارات قوية أو مستمرة — راجعي طبيبة جلدية لإرشاد شخصي."
        )
    return out


def build_care_course(
    *,
    overall_score: Any,
    issue_codes: list[str] | None,
    skin_type: str | None = None,
    sensitivity: str | None = None,
    cycle_phase: str | None = None,
    course_type: str | None = None,
    language: str = "en",
) -> dict[str, Any]:
    """Pure deterministic builder. Type is derived from score when omitted."""
    score = parse_overall_score(overall_score)
    derived = course_type_for_score(overall_score)
    kind = str(course_type or derived).strip().lower() or derived
    if kind not in {"care", "maintenance"}:
        raise ValueError(f"course_type={kind!r} invalid")
    if kind != derived:
        raise ValueError(
            f"course_type={kind!r} not allowed for overall_score={overall_score}"
        )

    findings = normalize_issue_codes(issue_codes)
    sensitive = _is_sensitive(sensitivity)
    if str(sensitivity or "").strip().lower() == "high":
        sensitive = True

    concerns = _pick_concerns(findings, overall_score=score, course_type=kind)
    days = _duration_days(kind, overall_score=score, findings=concerns)
    weeks = max(1, int(days // 7))
    lang = _lang(language)
    focus = _focus_items(
        concerns,
        language=lang,
        skin_type=skin_type,
        duration_days=days,
    )

    # Single copy of each user-facing block (PROMPT 46C F3) — no focus_areas alias.
    plan: dict[str, Any] = {
        "type": kind,
        "title": _TITLES[kind][lang],
        "duration_weeks": weeks,
        "duration_days": days,
        "repeating": kind == "maintenance",
        "focus": focus,
        "weekly_outline": _weekly_outline(
            weeks=weeks, focus_items=focus, language=lang
        ),
        "rescan_checkpoint_week": weeks,
        "cautions": _cautions(
            language=lang,
            overall_score=score,
            findings=concerns,
            sensitive=sensitive,
        ),
        "skin_type": (skin_type or "").strip().lower() or None,
        "sensitivity": (sensitivity or "").strip().lower() or None,
        "cycle_phase": (cycle_phase or "").strip().lower() or None,
        "disclaimer": (
            "General Ciloria care-course guidance — not a substitute for specialist advice."
            if lang == "en"
            else "إرشاد عام لكورس عناية سيلوريا — مش بديل عن استشارة متخصصة."
        ),
    }
    return plan
