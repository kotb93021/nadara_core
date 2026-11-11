"""PROMPT 43A/46 — deterministic face-scan CARE course builder (no model call).

Care course = كورس عناية. Never treat/cure/علاجي or آمن/"safe".
User-visible strings must NOT contain TODO(expert-review); see docs/EXPERT_REVIEW.md.
"""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any

from lib.services.concern_normalize import normalize_concern, normalize_concerns
from lib.services.ingredient_guidance import guidance_for_category
from lib.services.routine_taxonomy import CANONICAL_CATEGORIES

# Concern codes derived from face-scan findings (NOT product categories).
# Includes builder-only "barrier" (not a face-scan alias code).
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

# Extra aliases not in data/concern_aliases.json (builder-only codes).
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

# Concern → preferred product category (official 8).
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
        "en": "Comfort looked low, so barrier moisture is a focus for steadier softness.",
        "ar": "الراحة كانت منخفضة، فترطيب الحاجز تركيز لتثبيت الليونة.",
    },
    "oiliness": {
        "en": "Oiliness cues guide cleansing toward a lighter midday feel.",
        "ar": "إشارات الدهنية توجّه التنظيف نحو إحساس أخف في منتصف اليوم.",
    },
    "sensitivity": {
        "en": "Redness or reactivity cues keep this category gentle and simple.",
        "ar": "إشارات الاحمرار أو الحساسية تخلي الفئة دي لطيفة وبسيطة.",
    },
    "texture": {
        "en": "Texture cues suggest spaced, gentle refining — never every night at once.",
        "ar": "إشارات الملمس تقترح تقشيرًا لطيفًا متباعدًا — مش كل ليلة دفعة واحدة.",
    },
    "barrier": {
        "en": "Barrier comfort is the priority so skin feels calmer day to day.",
        "ar": "راحة الحاجز أولوية عشان البشرة تحس بهدوء يوم ورا يوم.",
    },
    "redness": {
        "en": "Redness cues keep this category gentle and simple.",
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


# Backward-compatible alias used by older tests / imports.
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
        # Map redness → sensitivity category path still uses redness code.
        if concern is None or concern in seen:
            continue
        seen.add(concern)
        out.append(concern)
    # Also accept already-normalized lists from normalize_concerns.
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


def _duration_days(course_type: str, *, overall_score: Decimal | None, findings: list[str]) -> int:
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
    # Guarantee >= 2
    if len(bullets) < 2:
        if language.startswith("ar"):
            bullets.extend(
                [
                    "مكوّنات واضحة على العبوة تقدري تفحصيها.",
                    "قوام يناسب بشرتكِ من غير إحساس ثقل زيادة.",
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
    used_categories: set[str] = set()
    for concern in concerns:
        category = _CONCERN_TO_CATEGORY.get(concern, "moisturizers_barrier")
        if category not in CANONICAL_CATEGORIES:
            category = "moisturizers_barrier"
        # Prefer unique categories; if clash, still emit with same category.
        used_categories.add(category)
        reason = _REASON.get(concern, {}).get(lang) or _REASON["dullness"][lang]
        items.append(
            {
                "category": category,
                "concern": concern,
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


def _weekly_outline(
    *,
    weeks: int,
    focus_items: list[dict[str, Any]],
    language: str,
) -> list[dict[str, Any]]:
    lang = _lang(language)
    concerns = [f.get("concern") for f in focus_items if f.get("concern")]
    hint = ", ".join(str(c) for c in concerns[:3]) or ("care" if lang == "en" else "عناية")
    out: list[dict[str, Any]] = []
    for w in range(1, weeks + 1):
        if w <= 2:
            title = "Gentle adaptation" if lang == "en" else "تأقلم لطيف"
            bullets = (
                [
                    "Keep cleanser and moisturizer steady.",
                    "Notice comfort; add one new step only when ready.",
                ]
                if lang == "en"
                else [
                    "ثبّتي الغسول والمرطب.",
                    "راقبي الراحة؛ أضيفي خطوة جديدة واحدة لما تكوني جاهزة.",
                ]
            )
        elif w == weeks:
            title = "Re-scan checkpoint" if lang == "en" else "نقطة إعادة المسح"
            bullets = (
                [
                    "Review what felt comfortable.",
                    f"Re-scan your face; compare focus: {hint}.",
                ]
                if lang == "en"
                else [
                    "راجعي إيه اللي حسّيتي براحته.",
                    f"أعيدي مسح الوجه؛ قارني التركيز: {hint}.",
                ]
            )
        else:
            idx = min(w - 3, len(focus_items) - 1)
            active = focus_items[max(0, idx)]
            concern = active.get("concern") or "care"
            cat = active.get("category") or "moisturizers_barrier"
            title = (
                f"Add focus — {concern}"
                if lang == "en"
                else f"أضيفي التركيز — {concern}"
            )
            bullets = (
                [
                    f"Introduce one product in {cat} for {concern}.",
                    "Keep prior steps; one new active only.",
                ]
                if lang == "en"
                else [
                    f"أدخلي منتجًا واحدًا في {cat} لـ {concern}.",
                    "حافظي على السابق؛ نشط جديد واحد فقط.",
                ]
            )
        out.append({"week": w, "title": title, "bullets": bullets})
    return out


def _cautions(*, language: str, overall_score: Decimal | None, findings: list[str], sensitive: bool) -> list[str]:
    lang = _lang(language)
    if lang == "ar":
        out = [
            "خدي الريتينويد والأحماض بهدوء — نشط جديد واحد في المرة، ووقّفي لو اللسعة استمرت.",
            "لو حامل أو مرضعة، تجنّبي النشطات القوية واسألي أخصائيتكِ إيه المناسب.",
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
        # Client may still send type; it must match the score rule.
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

    plan: dict[str, Any] = {
        "type": kind,
        "title": _TITLES[kind][lang],
        "duration_weeks": weeks,
        "duration_days": days,
        "repeating": kind == "maintenance",
        "focus": focus,
        # Keep focus_areas alias for older mobile parsers (same payload).
        "focus_areas": focus,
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
