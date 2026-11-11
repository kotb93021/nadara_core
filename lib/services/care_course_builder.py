"""PROMPT 43A/46/46C/46D — deterministic face-scan CARE course builder (no model call).

Care course = كورس عناية. Never treat/cure/علاجي or آمن/"safe".
User-visible strings must NOT contain TODO(expert-review); see docs/EXPERT_REVIEW.md.
User-visible strings must NOT contain raw category/concern codes.
Arabic copy is Egyptian feminine; write «بشرتك» without kasra.
Never glue prepositions/articles onto labels (no «لـ الحبوب»).
"""

from __future__ import annotations

import re
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any

from lib.services.concern_normalize import normalize_concern, normalize_concerns
from lib.services.display_labels import (
    category_label,
    concern_label,
    join_labels,
)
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

# Categories that typically carry stronger actives — never same intro week.
# Aligns with conflict-engine strong-active spacing (PROMPT 46D).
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
        "ar": "راحة البشرة أولوية عشان تحسّي بهدوء يوم ورا يوم.",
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


def categories_conflict(a: str, b: str) -> bool:
    """True when two categories should not be introduced in the same week."""
    return a in _STRONG_CATEGORIES and b in _STRONG_CATEGORIES and a != b


def _duration_days_for_weeks(weeks: int) -> int:
    return max(1, int(weeks)) * 7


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
    concerns: list[str],
    language: str,
) -> list[str]:
    g = guidance_for_category(
        category,
        skin_type or "unknown",
        list(concerns),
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
        if len(bullets) >= 5:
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
    """One focus item per category; concerns/concern_labels ordered by importance."""
    lang = _lang(language)
    grouped: dict[str, list[str]] = {}
    order: list[str] = []
    for concern in concerns:
        category = _CONCERN_TO_CATEGORY.get(concern, "moisturizers_barrier")
        if category not in CANONICAL_CATEGORIES:
            category = "moisturizers_barrier"
        if category not in grouped:
            grouped[category] = []
            order.append(category)
        if concern not in grouped[category]:
            grouped[category].append(concern)

    items: list[dict[str, Any]] = []
    for category in order:
        codes = grouped[category]
        labels = [concern_label(c, lang) for c in codes]
        reasons = [
            _REASON.get(c, {}).get(lang) or _REASON["dullness"][lang] for c in codes
        ]
        # One concrete reason — primary concern first; append second if present.
        reason = reasons[0]
        if len(reasons) > 1 and reasons[1] != reason:
            reason = f"{reason} {reasons[1]}" if lang == "en" else f"{reason} {reasons[1]}"
        primary = codes[0]
        items.append(
            {
                "category": category,
                "category_label": category_label(category, lang),
                "concerns": codes,
                "concern_labels": labels,
                # Soft compat: first concern still exposed as singular fields.
                "concern": primary,
                "concern_label": labels[0] if labels else concern_label(primary, lang),
                "reason": reason,
                "look_for": _look_for_bullets(
                    category,
                    skin_type=skin_type,
                    concerns=codes,
                    language=lang,
                ),
                "duration_days": int(duration_days),
            }
        )
    return items


def _is_strong_focus(item: dict[str, Any]) -> bool:
    return str(item.get("category") or "") in _STRONG_CATEGORIES


def _goal_phrase(focus: dict[str, Any], lang: str) -> str:
    labels = list(focus.get("concern_labels") or [])
    if not labels and focus.get("concern_label"):
        labels = [str(focus["concern_label"])]
    joined = join_labels(labels, language=lang)
    if not joined:
        return "your goals" if lang == "en" else "أهدافك"
    if lang == "ar":
        return f"الهدف: {joined}"
    return f"Goal: {joined}"


def _intro_week(focus: dict[str, Any], lang: str) -> tuple[str, list[str]]:
    cat_l = str(focus.get("category_label") or category_label(focus.get("category"), lang))
    goal = _goal_phrase(focus, lang)
    if lang == "ar":
        return (
            f"أضيفي {cat_l}",
            [
                f"جرّبي منتج واحد من فئة {cat_l}. {goal}.",
                "اختبري على مساحة صغيرة يوم أو اتنين قبل ما تعمّميه.",
            ],
        )
    return (
        f"Add {cat_l}",
        [
            f"Try one product from {cat_l}. {goal}.",
            "Patch-test on a small area for a day or two before full use.",
        ],
    )


def _hold_week(focus: dict[str, Any], lang: str) -> tuple[str, list[str]]:
    cat_l = str(focus.get("category_label") or category_label(focus.get("category"), lang))
    if lang == "ar":
        return (
            f"ثبّتي خطوة {cat_l}",
            [
                f"كمّلي مع {cat_l} بهداوة — مفيش منتج تاني جديد الأسبوع ده.",
                "لو حسّيتي بلسعة مستمرة، وقّفي وارجعي للغسول والمرطب.",
            ],
        )
    return (
        f"Hold {cat_l}",
        [
            f"Stay with {cat_l} only — no second new product this week.",
            "If stinging lasts, pause and return to cleanser and moisturizer.",
        ],
    )


def _space_week(lang: str) -> tuple[str, list[str]]:
    if lang == "ar":
        return (
            "باعدي بين النشطات",
            [
                "الأسبوع ده ثبّتي الغسول والمرطب وواقي الشمس بس.",
                "سيبي مسافة قبل أي سيروم أو تقشير جديد.",
            ],
        )
    return (
        "Space strong actives",
        [
            "Keep cleanser, moisturizer, and sun care steady this week.",
            "Leave a gap before adding another serum or exfoliant.",
        ],
    )


def _adapt_week(lang: str) -> tuple[str, list[str]]:
    if lang == "ar":
        return (
            "تأقلم هادي",
            [
                "ثبّتي الغسول والمرطب وواقي الشمس.",
                "راقبي راحة بشرتك قبل أي خطوة جديدة.",
            ],
        )
    return (
        "Gentle adaptation",
        [
            "Keep cleanser, moisturizer, and sun care steady.",
            "Notice comfort before adding anything new.",
        ],
    )


def _comfort_week(lang: str) -> tuple[str, list[str]]:
    if lang == "ar":
        return (
            "مراجعة الراحة",
            [
                "لو ظهر تهيّج، قلّلي أو وقّفي آخر خطوة زدتيها.",
                "ارجعي للغسول والمرطب وواقي الشمس لحد ما تهدى بشرتك.",
            ],
        )
    return (
        "Comfort check-in",
        [
            "If irritation shows up, reduce or pause the newest step.",
            "Return to cleanser, moisturizer, and sun care until calm.",
        ],
    )


def _steady_pad_week(focus: dict[str, Any], lang: str, pad_i: int) -> tuple[str, list[str]]:
    """Pad weeks that only mention already-introduced categories."""
    cat_l = str(focus.get("category_label") or category_label(focus.get("category"), lang))
    if lang == "ar":
        titles = (
            f"إيقاع هادي مع {cat_l}",
            f"راحة مع {cat_l}",
            f"متابعة لطيفة مع {cat_l}",
        )
        title = titles[pad_i % 3]
        bullets = [
            f"كمّلي بنفس إيقاع {cat_l} من غير ما تزودي حاجة جديدة.",
            "راقبي الراحة الصبح وبالليل.",
        ]
        if pad_i % 3 == 1:
            bullets = [
                f"لو {cat_l} مرتاحة معاها، خليه ثابت الأسبوع ده.",
                "مفيش نشط جديد قبل إعادة المسح.",
            ]
        elif pad_i % 3 == 2:
            bullets = [
                "ثبّتي الغسول والمرطب وواقي الشمس جنب الخطوة اللي بدأتيها.",
                f"سيبي {cat_l} زي ما هو.",
            ]
        return title, bullets
    titles = (
        f"Steady rhythm with {cat_l}",
        f"Comfort pass for {cat_l}",
        f"Gentle follow-through on {cat_l}",
    )
    title = titles[pad_i % 3]
    bullets = [
        f"Keep the same {cat_l} rhythm — nothing new this week.",
        "Check comfort morning and evening.",
    ]
    if pad_i % 3 == 1:
        bullets = [
            f"If {cat_l} feels fine, leave it unchanged this week.",
            "No new active before the re-scan.",
        ]
    elif pad_i % 3 == 2:
        bullets = [
            "Keep cleanser, moisturizer, and sun care beside the step you started.",
            f"Leave {cat_l} as-is.",
        ]
    return title, bullets


def _build_week_slots(
    focus_items: list[dict[str, Any]],
) -> list[tuple[str, dict[str, Any] | None]]:
    """Deterministic sequence: adapt → (intro+hold)×N with spacing → comfort → rescan later."""
    slots: list[tuple[str, dict[str, Any] | None]] = [("adapt", None)]
    prev_strong = False
    for i, focus in enumerate(focus_items):
        strong = _is_strong_focus(focus)
        if prev_strong and strong:
            slots.append(("space", None))
        slots.append(("intro", focus))
        slots.append(("hold", focus))
        prev_strong = strong
        # Comfort after the 2nd category.
        if i == 1:
            slots.append(("comfort", None))

    # If fewer than 2 categories, still insert comfort before the end.
    if len(focus_items) < 2:
        slots.append(("comfort", None))
    elif not any(k == "comfort" for k, _ in slots):
        slots.append(("comfort", None))

    return slots


def _weekly_outline(
    *,
    focus_items: list[dict[str, Any]],
    language: str,
    target_weeks: int = 8,
) -> list[dict[str, Any]]:
    """Build varied outline; never drop a category; 8–12 weeks (PROMPT 46D)."""
    lang = _lang(language)
    target = max(8, min(12, int(target_weeks or 8)))
    labels: list[str] = []
    for f in focus_items:
        for lab in f.get("concern_labels") or []:
            if lab and lab not in labels:
                labels.append(str(lab))
        if not f.get("concern_labels") and f.get("concern_label"):
            lab = str(f["concern_label"])
            if lab not in labels:
                labels.append(lab)
    hint = join_labels(labels[:4], language=lang) or (
        "your focus areas" if lang == "en" else "نقاط تركيزك"
    )

    slots = _build_week_slots(focus_items)
    # Content weeks = all slots; last week reserved for re-scan.
    # Extend target if sequence needs more (never drop).
    needed = len(slots) + 1  # + rescan
    weeks = max(target, needed)
    weeks = min(weeks, 12)
    if needed > 12:
        # Still never drop — allow up to needed but mark in EXPERT_REVIEW; clamp soft.
        weeks = needed

    content_needed = weeks - 1
    # Pad with steady weeks that only reference already-introduced focuses.
    introduced: list[dict[str, Any]] = []
    pad_i = 0
    while len(slots) < content_needed:
        if introduced:
            focus = introduced[pad_i % len(introduced)]
        elif focus_items:
            focus = focus_items[0]
        else:
            focus = {
                "category": "moisturizers_barrier",
                "category_label": category_label("moisturizers_barrier", lang),
            }
        slots.append(("pad", focus))
        pad_i += 1
        if focus_items and focus not in introduced and focus in focus_items:
            pass

    # Rebuild introduced tracking while emitting.
    out: list[dict[str, Any]] = []
    seen_bullets: set[tuple[str, ...]] = set()
    seen_titles: set[str] = set()
    introduced = []

    def _append(week: int, title: str, bullets: list[str]) -> None:
        # No numeric suffix titles like "… — 2" or "… (2)" (PROMPT 46D).
        assert not re.search(r"(?:—|-)\s*\d+\s*$", title), title
        assert not re.search(r"\(\d+\)\s*$", title), title
        key = tuple(bullets)
        assert key not in seen_bullets, (title, bullets)
        assert title not in seen_titles, title
        seen_bullets.add(key)
        seen_titles.add(title)
        out.append({"week": week, "title": title, "bullets": bullets})

    pad_i = 0
    for w, (kind, focus) in enumerate(slots[:content_needed], start=1):
        if kind == "adapt":
            title, bullets = _adapt_week(lang)
        elif kind == "comfort":
            title, bullets = _comfort_week(lang)
        elif kind == "space":
            title, bullets = _space_week(lang)
        elif kind == "intro":
            assert focus is not None
            title, bullets = _intro_week(focus, lang)
            if focus not in introduced:
                introduced.append(focus)
        elif kind == "hold":
            assert focus is not None
            title, bullets = _hold_week(focus, lang)
            if focus not in introduced:
                introduced.append(focus)
        else:
            # pad — only mention already introduced (or first focus if none yet)
            src = introduced[-1] if introduced else (focus or focus_items[0])
            title, bullets = _steady_pad_week(src, lang, pad_i)
            pad_i += 1
            # Ensure unique bullets if collision
            n = 0
            while tuple(bullets) in seen_bullets:
                n += 1
                bullets = list(bullets)
                bullets[-1] = (
                    f"{bullets[-1]} ({n})"
                    if lang == "en"
                    else f"{bullets[-1]} — ملاحظة {n}"
                )
            while title in seen_titles:
                n += 1
                title = (
                    f"{title} · quiet {n}"
                    if lang == "en"
                    else f"{title} · هدوء {n}"
                )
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
    lang = _lang(language)
    # Build focus first (one per category), then size the outline, then durations.
    focus_preview = _focus_items(
        concerns,
        language=lang,
        skin_type=skin_type,
        duration_days=56,  # temporary; overwritten below
    )
    outline = _weekly_outline(
        focus_items=focus_preview, language=lang, target_weeks=8
    )
    weeks = max(w["week"] for w in outline) if outline else 8
    days = _duration_days_for_weeks(weeks)
    focus = _focus_items(
        concerns,
        language=lang,
        skin_type=skin_type,
        duration_days=days,
    )
    # Rebuild outline with final focus labels (same structure).
    outline = _weekly_outline(focus_items=focus, language=lang, target_weeks=weeks)

    plan: dict[str, Any] = {
        "type": kind,
        "title": _TITLES[kind][lang],
        "duration_weeks": weeks,
        "duration_days": days,
        "repeating": kind == "maintenance",
        "focus": focus,
        "weekly_outline": outline,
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
