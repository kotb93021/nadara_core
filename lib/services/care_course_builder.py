"""PROMPT 43A — deterministic face-scan CARE course builder (no model call).

Care course = كورس عناية. Never use treat/cure/treatment/علاجي or safe/آمن.
Every user-facing string is TODO(expert-review) until a clinician signs off.
"""

from __future__ import annotations

from typing import Any

# The 8 care-focus categories (skin findings — not product slots).
CARE_FOCUS_CATEGORIES: tuple[str, ...] = (
    "acne",
    "pigmentation",
    "dullness",
    "dehydration",
    "oiliness",
    "redness",
    "texture",
    "barrier",
)

# Issue-code aliases → one of the 8.
_ISSUE_ALIASES: dict[str, str] = {
    "acne": "acne",
    "blemishes": "acne",
    "breakouts": "acne",
    "حبوب": "acne",
    "بثور": "acne",
    "pigmentation": "pigmentation",
    "dark_spots": "pigmentation",
    "uneven_tone": "pigmentation",
    "بقع": "pigmentation",
    "تصبغ": "pigmentation",
    "dullness": "dullness",
    "radiance": "dullness",
    "glow": "dullness",
    "بهتان": "dullness",
    "dehydration": "dehydration",
    "dryness": "dehydration",
    "dry": "dehydration",
    "جفاف": "dehydration",
    "oiliness": "oiliness",
    "oily": "oiliness",
    "shine": "oiliness",
    "لمعان": "oiliness",
    "دهنية": "oiliness",
    "redness": "redness",
    "sensitivity": "redness",
    "irritation": "redness",
    "احمرار": "redness",
    "texture": "texture",
    "pores": "texture",
    "roughness": "texture",
    "مسام": "texture",
    "barrier": "barrier",
    "tightness": "barrier",
    "flaky": "barrier",
}

# Guidance table: look_for + base frequency. TODO(expert-review) on every line.
_GUIDANCE: dict[str, dict[str, dict[str, str]]] = {
    "acne": {
        "en": {
            "why": "TODO(expert-review): Clarity cues in the scan pointed here.",
            "look_for": "TODO(expert-review): Calmer midday comfort and fewer fresh marks.",
            "freq": "TODO(expert-review): Keep one clarifying step most evenings.",
            "freq_sensitive": "TODO(expert-review): Patch-test and use clarifying step slowly, 2–3 evenings/week.",
        },
        "ar": {
            "why": "TODO(expert-review): إشارات الصفاوة في المسح وجّهتنا هنا.",
            "look_for": "TODO(expert-review): راقبي راحة منتصف اليوم وقلّة العلامات الجديدة.",
            "freq": "TODO(expert-review): خطوة توضيح واحدة واحدة في معظم الأمسيات.",
            "freq_sensitive": "TODO(expert-review): اختبري على رقعة واستخدمي الخطوة ببطء، ٢–٣ أمسيات/أسبوع.",
        },
    },
    "pigmentation": {
        "en": {
            "why": "TODO(expert-review): Tone evenness looked softer in the scan.",
            "look_for": "TODO(expert-review): Softer contrast in areas that catch light.",
            "freq": "TODO(expert-review): Daily daytime protection plus one even-tone step at night.",
            "freq_sensitive": "TODO(expert-review): Daily protection; add even-tone step every other night, slowly.",
        },
        "ar": {
            "why": "TODO(expert-review): توحيد اللون ظهر أضعف في المسح.",
            "look_for": "TODO(expert-review): راقبي تباين أخف في المناطق اللي بتلمع أكتر.",
            "freq": "TODO(expert-review): حماية نهارية يومية مع خطوة توحيد بالليل.",
            "freq_sensitive": "TODO(expert-review): حماية يومية؛ أضيفي خطوة التوحيد ليلة بعد ليلة بهدوء.",
        },
    },
    "dullness": {
        "en": {
            "why": "TODO(expert-review): Glow / freshness scored softer.",
            "look_for": "TODO(expert-review): An even soft glow without a heavy feel.",
            "freq": "TODO(expert-review): Steady cleanser + moisturizer morning and night.",
            "freq_sensitive": "TODO(expert-review): Ultra-gentle cleanse; moisturize morning and night.",
        },
        "ar": {
            "why": "TODO(expert-review): درجة الإشراق كانت أضعف.",
            "look_for": "TODO(expert-review): بريق لطيف متساوٍ من غير إحساس ثقيل.",
            "freq": "TODO(expert-review): غسول ومرطب ثابتين صباحًا ومساءً.",
            "freq_sensitive": "TODO(expert-review): غسول لطيف جدًا؛ رطّبي صباحًا ومساءً.",
        },
    },
    "dehydration": {
        "en": {
            "why": "TODO(expert-review): Moisture comfort needed steadier support.",
            "look_for": "TODO(expert-review): Morning softness and less tight feel after washing.",
            "freq": "TODO(expert-review): Layer light hydration morning and night.",
            "freq_sensitive": "TODO(expert-review): Simple hydrating layers only; avoid stacking actives.",
        },
        "ar": {
            "why": "TODO(expert-review): الراحة من الترطيب محتاجة دعم أثبَت.",
            "look_for": "TODO(expert-review): ليونة صباحية وقلّة الشدّ بعد الغسيل.",
            "freq": "TODO(expert-review): طبقات ترطيب خفيفة صباحًا ومساءً.",
            "freq_sensitive": "TODO(expert-review): طبقات ترطيب بسيطة فقط؛ بلا تكديس نشطات.",
        },
    },
    "oiliness": {
        "en": {
            "why": "TODO(expert-review): Shine balance was a louder cue.",
            "look_for": "TODO(expert-review): Less midday shine with comfort still intact.",
            "freq": "TODO(expert-review): Light textures twice daily; skip heavy layers.",
            "freq_sensitive": "TODO(expert-review): Light textures twice daily; change one product at a time.",
        },
        "ar": {
            "why": "TODO(expert-review): توازن اللمعان كان أوضح في المسح.",
            "look_for": "TODO(expert-review): لمعان منتصف يوم أقل مع راحة مستمرة.",
            "freq": "TODO(expert-review): قوام خفيف مرتين يوميًا؛ بلا طبقات ثقيلة.",
            "freq_sensitive": "TODO(expert-review): قوام خفيف مرتين يوميًا؛ غيّري منتج واحد في المرة.",
        },
    },
    "redness": {
        "en": {
            "why": "TODO(expert-review): Comfort / calm cues asked for a quieter plan.",
            "look_for": "TODO(expert-review): Less visible flush after cleansing or weather shifts.",
            "freq": "TODO(expert-review): Keep the base routine simple every day.",
            "freq_sensitive": "TODO(expert-review): Keep the base routine minimal; pause new actives.",
        },
        "ar": {
            "why": "TODO(expert-review): إشارات الراحة طلبت خطة أهدأ.",
            "look_for": "TODO(expert-review): احمرار أقل بعد الغسول أو تغيّر الجو.",
            "freq": "TODO(expert-review): خلّي الأساس بسيط كل يوم.",
            "freq_sensitive": "TODO(expert-review): أساس بسيط جدًا؛ أوقفي أي نشط جديد.",
        },
    },
    "texture": {
        "en": {
            "why": "TODO(expert-review): Surface smoothness looked uneven.",
            "look_for": "TODO(expert-review): Softness to the touch over 2–3 weeks.",
            "freq": "TODO(expert-review): One texture step a few evenings per week.",
            "freq_sensitive": "TODO(expert-review): One gentle texture step, slowly, after patch-test.",
        },
        "ar": {
            "why": "TODO(expert-review): نعومة السطح ظهرت غير متساوية.",
            "look_for": "TODO(expert-review): نعومة عند اللمس خلال ٢–٣ أسابيع.",
            "freq": "TODO(expert-review): خطوة ملمس بضع أمسيات في الأسبوع.",
            "freq_sensitive": "TODO(expert-review): خطوة ملمس لطيفة ببطء بعد اختبار رقعة.",
        },
    },
    "barrier": {
        "en": {
            "why": "TODO(expert-review): Barrier comfort needed priority in the plan.",
            "look_for": "TODO(expert-review): Less tightness and fewer dry patches.",
            "freq": "TODO(expert-review): Moisturize morning and night without skipping.",
            "freq_sensitive": "TODO(expert-review): Moisturize morning and night; hold off strong actives.",
        },
        "ar": {
            "why": "TODO(expert-review): راحة الحاجز محتاجة أولوية في الخطة.",
            "look_for": "TODO(expert-review): شدّ أقل وبقع جافة أقل.",
            "freq": "TODO(expert-review): رطّبي صباحًا ومساءً من غير تخطّي.",
            "freq_sensitive": "TODO(expert-review): رطّبي صباحًا ومساءً؛ أجّلي النشطات القوية.",
        },
    },
}

_TITLES = {
    "care": {
        "en": "TODO(expert-review): Care course",
        "ar": "TODO(expert-review): كورس عناية",
    },
    "improvement": {
        "en": "TODO(expert-review): Improvement course",
        "ar": "TODO(expert-review): كورس تحسين",
    },
    "maintenance": {
        "en": "TODO(expert-review): Maintenance & care course",
        "ar": "TODO(expert-review): كورس الحفاظ والعناية",
    },
}

_CAUTIONS = {
    "en": {
        "retinoid_acid": (
            "TODO(expert-review): Go slow with retinoids and acids — "
            "one new active at a time, and pause if sting lasts."
        ),
        "pregnancy": (
            "TODO(expert-review): If pregnant or breastfeeding, skip strong "
            "actives and ask your clinician what fits."
        ),
        "dermatologist": (
            "TODO(expert-review): Findings look intense or lasting — "
            "see a dermatologist for personal guidance."
        ),
    },
    "ar": {
        "retinoid_acid": (
            "TODO(expert-review): خدي الريتينويد والأحماض بهدوء — "
            "نشط جديد واحد في المرة، ووقّفي لو اللسعة استمرت."
        ),
        "pregnancy": (
            "TODO(expert-review): لو حامل أو مرضعة، تجنّبي النشطات القوية "
            "واسألي أخصائيتكِ إيه المناسب."
        ),
        "dermatologist": (
            "TODO(expert-review): الإشارات قوية أو مستمرة — "
            "راجعي طبيبة جلدية لإرشاد شخصي."
        ),
    },
}


def course_types_for_score(overall_score: float) -> tuple[str, ...]:
    """Below 9 → care only; 9+ → improvement or maintenance choice."""
    if float(overall_score) < 9:
        return ("care",)
    return ("improvement", "maintenance")


def normalize_issue_codes(issue_codes: list[str] | None) -> list[str]:
    out: list[str] = []
    seen: set[str] = set()
    for raw in issue_codes or []:
        key = str(raw or "").strip().lower().replace(" ", "_")
        cat = _ISSUE_ALIASES.get(key) or (
            key if key in CARE_FOCUS_CATEGORIES else None
        )
        if cat is None or cat in seen:
            continue
        seen.add(cat)
        out.append(cat)
    return out


def _lang(language: str | None) -> str:
    return "ar" if str(language or "en").lower().startswith("ar") else "en"


def _is_sensitive(sensitivity: str | None) -> bool:
    s = str(sensitivity or "").strip().lower()
    return s in {"high", "medium", "sensitive", "مرتفعة", "متوسطة"}


def _duration_weeks(
    course_type: str,
    *,
    overall_score: float,
    findings: list[str],
) -> int:
    if course_type in {"improvement", "maintenance"}:
        return 4
    # care: 6 or 8 by number/severity
    severe = float(overall_score) <= 5 or len(findings) >= 3
    return 8 if severe else 6


def _pick_focus(
    findings: list[str],
    *,
    overall_score: float,
    course_type: str,
) -> list[str]:
    picks = list(findings)
    # Score-driven fallbacks when few issue codes.
    if float(overall_score) < 7 and "dullness" not in picks:
        picks.append("dullness")
    if float(overall_score) <= 5 and "barrier" not in picks:
        picks.append("barrier")
    if course_type == "maintenance" and not picks:
        picks = ["barrier", "dullness"]
    if not picks:
        picks = ["dullness"]
    # Cap 2–4
    if len(picks) == 1 and course_type != "maintenance":
        # Keep at least 2 when possible by adding a soft companion.
        companion = "barrier" if picks[0] != "barrier" else "dullness"
        picks.append(companion)
    return picks[:4]


def _focus_areas(
    categories: list[str],
    *,
    language: str,
    sensitive: bool,
) -> list[dict[str, str]]:
    lang = _lang(language)
    areas: list[dict[str, str]] = []
    for cat in categories:
        row = _GUIDANCE[cat][lang]
        areas.append(
            {
                "category": cat,
                "why": row["why"],
                "look_for": row["look_for"],
                "frequency_note": row["freq_sensitive"] if sensitive else row["freq"],
            }
        )
    return areas


def _weekly_outline(
    *,
    weeks: int,
    focus_categories: list[str],
    language: str,
    sensitive: bool,
) -> list[dict[str, Any]]:
    lang = _lang(language)
    focus_hint = ", ".join(focus_categories[:3]) or ("care" if lang == "en" else "عناية")
    out: list[dict[str, Any]] = []
    for w in range(1, weeks + 1):
        if w <= 2:
            title = (
                "TODO(expert-review): Gentle adaptation"
                if lang == "en"
                else "TODO(expert-review): تأقلم لطيف"
            )
            bullets = (
                [
                    "TODO(expert-review): Keep cleanser + moisturizer only.",
                    "TODO(expert-review): Notice comfort; no new actives yet.",
                ]
                if lang == "en"
                else [
                    "TODO(expert-review): غسول ومرطب فقط.",
                    "TODO(expert-review): راقبي الراحة؛ من غير نشطات جديدة.",
                ]
            )
            if sensitive and lang == "en":
                bullets.append(
                    "TODO(expert-review): Patch-test anything new before full face."
                )
            elif sensitive:
                bullets.append(
                    "TODO(expert-review): اختبري أي جديد على رقعة قبل الوجه كامل."
                )
        elif w == weeks:
            title = (
                "TODO(expert-review): Re-scan checkpoint"
                if lang == "en"
                else "TODO(expert-review): نقطة إعادة المسح"
            )
            bullets = (
                [
                    "TODO(expert-review): Review what felt comfortable.",
                    f"TODO(expert-review): Re-scan face; compare focus: {focus_hint}.",
                ]
                if lang == "en"
                else [
                    "TODO(expert-review): راجعي إيه اللي حسّيتي براحته.",
                    f"TODO(expert-review): أعيدي مسح الوجه؛ قارني التركيز: {focus_hint}.",
                ]
            )
        else:
            # Add focus one active at a time after week 2.
            idx = min(w - 3, len(focus_categories) - 1)
            active = focus_categories[max(0, idx)]
            title = (
                f"TODO(expert-review): Add focus — {active}"
                if lang == "en"
                else f"TODO(expert-review): أضيفي التركيز — {active}"
            )
            bullets = (
                [
                    f"TODO(expert-review): Introduce one step for {active}.",
                    "TODO(expert-review): Keep prior steps; one new active only.",
                ]
                if lang == "en"
                else [
                    f"TODO(expert-review): أدخلي خطوة واحدة لـ {active}.",
                    "TODO(expert-review): حافظي على السابق؛ نشط جديد واحد فقط.",
                ]
            )
        out.append({"week": w, "title": title, "bullets": bullets})
    return out


def _cautions(
    *,
    language: str,
    overall_score: float,
    findings: list[str],
    sensitive: bool,
) -> list[str]:
    lang = _lang(language)
    rows = _CAUTIONS[lang]
    out = [rows["retinoid_acid"], rows["pregnancy"]]
    severe = float(overall_score) <= 5 or (
        sensitive and len(findings) >= 3
    ) or ("redness" in findings and float(overall_score) <= 6)
    if severe:
        out.append(rows["dermatologist"])
    return out


def build_care_course(
    *,
    overall_score: float,
    issue_codes: list[str] | None,
    skin_type: str | None = None,
    sensitivity: str | None = None,
    cycle_phase: str | None = None,
    course_type: str,
    language: str = "en",
) -> dict[str, Any]:
    """Pure deterministic builder. Raises ValueError on type/score mismatch."""
    allowed = course_types_for_score(overall_score)
    kind = str(course_type or "").strip().lower()
    if kind not in allowed:
        raise ValueError(
            f"course_type={kind!r} not allowed for overall_score={overall_score}"
        )

    findings = normalize_issue_codes(issue_codes)
    sensitive = _is_sensitive(sensitivity)
    # High sensitivity always gentler path even if coded medium above.
    if str(sensitivity or "").strip().lower() == "high":
        sensitive = True

    focus_cats = _pick_focus(
        findings, overall_score=float(overall_score), course_type=kind
    )
    weeks = _duration_weeks(
        kind, overall_score=float(overall_score), findings=focus_cats
    )
    lang = _lang(language)
    title = _TITLES[kind][lang]

    plan: dict[str, Any] = {
        "type": kind,
        "title": title,
        "duration_weeks": weeks,
        "repeating": kind == "maintenance",
        "focus_areas": _focus_areas(
            focus_cats, language=lang, sensitive=sensitive
        ),
        "weekly_outline": _weekly_outline(
            weeks=weeks,
            focus_categories=focus_cats,
            language=lang,
            sensitive=sensitive,
        ),
        "rescan_checkpoint_week": weeks,
        "cautions": _cautions(
            language=lang,
            overall_score=float(overall_score),
            findings=focus_cats,
            sensitive=sensitive,
        ),
        "skin_type": (skin_type or "").strip().lower() or None,
        "sensitivity": (sensitivity or "").strip().lower() or None,
        "cycle_phase": (cycle_phase or "").strip().lower() or None,
        "disclaimer": (
            "TODO(expert-review): General Ciloria care-course guidance — "
            "not a substitute for specialist advice."
            if lang == "en"
            else "TODO(expert-review): إرشاد عام لكورس عناية سيلوريا — "
            "مش بديل عن استشارة متخصصة."
        ),
    }
    # cycle_phase currently informational only (reserved for future nudges).
    _ = skin_type
    return plan
