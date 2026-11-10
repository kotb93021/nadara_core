"""Deterministic educational ingredient guidance for scan reports.

No Gemini call. No brand / product names. No cure claims.
Copy is reviewed offline — see docs/EXPERT_REVIEW.md (no markers in user strings).
Prompt 27A reuses [guidance_for_category].
"""

from __future__ import annotations

from typing import Any

# Categories reused by prompt 27A / 42A (canonical 8 + general).
GUIDANCE_CATEGORIES: tuple[str, ...] = (
    "cleansers_removers",
    "moisturizers_barrier",
    "sun_care",
    "serums_treatments",
    "exfoliators",
    "toners_mists",
    "masks_extras",
    "eye_care",
    "general",
)

# Brands / SKUs that must never appear in guidance (fixtures + common EG market).
BANNED_BRAND_NEEDLES: tuple[str, ...] = (
    "cerave",
    "cera ve",
    "la roche",
    "laroche",
    "posay",
    "the ordinary",
    "ordinary",
    "bioderma",
    "vichy",
    "eucerin",
    "nivea",
    "neutrogena",
    "aveeno",
    "cetaphil",
    "dove",
    "garnier",
    "loreal",
    "l'oreal",
    "olay",
    "clinique",
    "kiehl",
    "drunk elephant",
    "paula's choice",
    "paulas choice",
    "cosrx",
    "innisfree",
    "hada labo",
    "mustela",
    "beesline",
    "johnson",
    "palmer",
    "vaseline",
    "nuxe",
    "uriage",
    "avene",
    "avène",
    "svr",
    "isispharma",
    "isis pharma",
    "pharmaceris",
    "ciloria",
)

# Flag id / needle → watch_out when present in THIS scan.
_FLAG_WATCH: tuple[tuple[str, str, str], ...] = (
    ("fragrance", "عطور / بارفان على الليبل", "fragrance / parfum on the label"),
    ("parfum", "عطور / بارفان على الليبل", "fragrance / parfum on the label"),
    ("perfume", "عطور / بارفان على الليبل", "fragrance / parfum on the label"),
    ("alcohol denat", "كحول مجفّف (Alcohol Denat.)", "drying alcohol (Alcohol Denat.)"),
    ("denatured alcohol", "كحول مجفّف (Alcohol Denat.)", "drying alcohol (Alcohol Denat.)"),
    ("isopropyl alcohol", "كحول مجفّف", "drying alcohol"),
    ("essential oil", "زيوت عطرية أساسية", "essential oils"),
    ("limonene", "ليمونين (مهيج شائع)", "limonene (common sensitizer)"),
    ("linalool", "لينالول (مهيج شائع)", "linalool (common sensitizer)"),
    (
        "coconut oil",
        "زيوت ممكن تسد المسام (مثل زيت جوز الهند)",
        "potentially pore-clogging oils (e.g. coconut oil)",
    ),
    (
        "isopropyl myristate",
        "مكوّنات كوميدوجينيك محتملة",
        "potentially comedogenic ingredients",
    ),
    ("sodium lauryl", "سرفكتانت قوي (SLS)", "strong surfactant (SLS)"),
    ("sls", "سرفكتانت قوي (SLS)", "strong surfactant (SLS)"),
)

# short texture tips by skin.
_TEXTURE_TIP: dict[str, tuple[str, str]] = {
    "oily": (
        "جرّبي جل أو لوشن خفيف — لو حسّيتي بدهنية زودي الغسول اللطيف مش الترطيب التقيل.",
        "Try a gel or light lotion — if it feels oily, refine cleansing rather than piling on heavy cream.",
    ),
    "dry": (
        "كريمات أغنى أو طبقة مرطب فوق السيروم بتفرق في الإحساس بالراحة.",
        "Richer creams or moisturizer over serum often feel more comfortable.",
    ),
    "combination": (
        "قوام متوسط، وممكن ترطبي أكتر على الخدود لو ناشفة.",
        "A medium texture works well; add more moisture on dry cheeks if needed.",
    ),
    "normal": (
        "لوشن أو كريم خفيف عادةً يكفي من غير تعقيد.",
        "A light lotion or cream is usually enough without extra steps.",
    ),
    "sensitive": (
        "قوام بسيط، وبعيد عن التقشير القوي والعطور.",
        "Keep textures simple; skip strong exfoliants and fragrance.",
    ),
}

_TEXTURE_GENERIC = (
    "اختاري القوام اللي بيريح بشرتكِ، وافحصي المكوّنات قبل الشراء.",
    "Choose a texture that feels good on your skin, and scan ingredients before you buy.",
)

# disclaimer — educational only.
_DISCLAIMER = (
    "ده توجيه تعليمي عام مش تشخيص طبي ولا ترشيح لمنتج معيّن.",
    "This is general educational guidance — not a medical diagnosis or a product recommendation.",
)

# per-category nudges (prompt 27A).
_CATEGORY_NUDGE: dict[str, tuple[str, str, str, str]] = {
    # type_ar, type_en, why_ar, why_en
    "cleansers_removers": (
        "غسول لطيف بدون عطور",
        "gentle fragrance-free cleanser",
        "ينضّف من غير ما ينشّف زيادة.",
        "Cleans without over-stripping.",
    ),
    "moisturizers_barrier": (
        "مرطب يناسب نوع بشرتكِ",
        "moisturizer matched to your skin",
        "الترطيب أساس الروتين.",
        "Hydration is a routine foundation.",
    ),
    "sun_care": (
        "واقي شمس يومي spf مناسب",
        "daily sunscreen with suitable SPF",
        "حماية الشمس جزء من العناية.",
        "Sun protection is part of care.",
    ),
    "serums_treatments": (
        "سيروم بتركيز هادي في البداية",
        "serum actives started gently",
        "التدريج بيقلل التهيج.",
        "Slow introduction lowers irritation risk.",
    ),
    "exfoliators": (
        "تقشير لطيف مش يومي بالضرورة",
        "gentle exfoliation — not necessarily daily",
        "زيادته ممكن تضايق البشرة.",
        "Overuse can bother skin.",
    ),
    "toners_mists": (
        "تونر مرطّب بسيط",
        "simple hydrating toner",
        "تجنّبي التونر الحاد بالكحول.",
        "Skip harsh alcohol-heavy toners.",
    ),
    "masks_extras": (
        "ماسك مرطّب أو مهدّئ من وقت للتاني",
        "occasional hydrating or calming mask",
        "مش بديل عن الروتين اليومي.",
        "Not a substitute for daily care.",
    ),
    "eye_care": (
        "كريم عين لطيف بدون عطور قوية",
        "gentle eye cream without strong fragrance",
        "منطقة العين حساسة.",
        "The eye area is delicate.",
    ),
    "general": (
        "مكوّنات واضحة على العبوة",
        "clear on-pack ingredients",
        "عشان تقدري تفحصيها.",
        "So you can scan before buying.",
    ),
}


def _arabic(language: str | None) -> bool:
    return (language or "ar").lower().startswith("ar")


def _norm_skin(skin_type: str | None) -> str:
    raw = (skin_type or "").strip().lower()
    aliases = {
        "دهنية": "oily",
        "جافة": "dry",
        "مختلطة": "combination",
        "عادية": "normal",
        "حساسة": "sensitive",
        "oily": "oily",
        "dry": "dry",
        "combination": "combination",
        "combo": "combination",
        "normal": "normal",
        "sensitive": "sensitive",
    }
    mapped = aliases.get(raw, raw)
    known = {"oily", "dry", "combination", "normal", "sensitive"}
    return mapped if mapped in known else "unknown"


def _norm_concerns(concerns: list[Any] | None) -> list[str]:
    out: list[str] = []
    mapping = {
        "حبوب": "acne",
        "acne": "acne",
        "تصبغات": "pigmentation",
        "pigmentation": "pigmentation",
        "جفاف": "dryness",
        "dryness": "dryness",
        "تجاعيد": "aging",
        "aging": "aging",
        "احمرار": "redness",
        "redness": "redness",
    }
    for item in concerns or []:
        key = str(item or "").strip().lower()
        if not key:
            continue
        mapped = mapping.get(key, key)
        if mapped not in out:
            out.append(mapped)
    return out


def _norm_category(category: str | None) -> str:
    from lib.services.routine_taxonomy import to_canonical_category

    raw = (category or "general").strip().lower().replace(" ", "_")
    if raw == "general":
        return "general"
    canon = to_canonical_category(raw)
    if canon in GUIDANCE_CATEGORIES:
        return canon
    return "general"


def _skin_look_for_rows(
    skin: str,
) -> list[tuple[tuple[str, str], tuple[str, str]]]:
    """educational look-for rows by skin type."""
    table: dict[str, list[tuple[tuple[str, str], tuple[str, str]]]] = {
        "oily": [
            (
                ("نياسيناميد", "niacinamide"),
                (
                    "بيساعد على مظهر المسام وتنظيم الإحساس بالدهنية.",
                    "Helps with the look of pores and oiliness feel.",
                ),
            ),
            (
                ("مرطبات خفيفة زي الجليسرين", "light humectants like glycerin"),
                ("ترطيب من غير قوام تقيل.", "Hydration without a heavy feel."),
            ),
            (
                ("قوام جل / لوشن خفيف", "gel / light lotion textures"),
                (
                    "أقل عرضة يحسّس باللزوجة على البشرة الدهنية.",
                    "Less likely to feel greasy on oily skin.",
                ),
            ),
            (
                (
                    "غير كوميدوجينيك (مذكور على العبوة)",
                    "non-comedogenic (on-pack claim)",
                ),
                (
                    "ادوري على الادّعاء ده كإشارة بحث — مش ضمان.",
                    "Treat the claim as a search hint — not a guarantee.",
                ),
            ),
        ],
        "dry": [
            (
                ("سيراميدات", "ceramides"),
                (
                    "بتدعم إحساس الحاجز الجلدي بالترطيب.",
                    "Support a comfortable, moisturized barrier feel.",
                ),
            ),
            (
                ("هيالورونيك أسيد / جليسرين", "hyaluronic acid / glycerin"),
                (
                    "يسحب الرطوبة للطبقة السطحية.",
                    "Draws moisture to the surface layers.",
                ),
            ),
            (
                ("قوام كريمي أو بلسم", "cream or balm textures"),
                (
                    "بيحبس الترطيب أحسن للبشرة الجافة.",
                    "Helps hold moisture on dry skin.",
                ),
            ),
            (
                (
                    "زيوت خفيفة مرطّبة (من غير عطور)",
                    "light emollient oils (fragrance-free)",
                ),
                ("نعومة من غير ريحة قوية.", "Softness without a strong scent."),
            ),
        ],
        "combination": [
            (
                ("نياسيناميد", "niacinamide"),
                (
                    "مناسب لمناطق الدهنية والجافة مع بعض.",
                    "Often suits mixed oily and dry areas.",
                ),
            ),
            (
                ("مرطب متوازن القوام", "balanced-texture moisturizer"),
                ("لا تقيل أوي ولا خفيف زيادة.", "Neither too heavy nor too thin."),
            ),
            (
                ("جليسرين / بانثينول", "glycerin / panthenol"),
                ("ترطيب لطيف على طول اليوم.", "Gentle all-day hydration feel."),
            ),
            (
                ("خالي من العطور إن أمكن", "fragrance-free when possible"),
                (
                    "أقل تهيّج للمناطق الحساسة.",
                    "Fewer scent-related irritants on reactive zones.",
                ),
            ),
        ],
        "normal": [
            (
                ("ترطيب بسيط ثابت", "simple steady hydration"),
                (
                    "روتين هادي من غير تعقيد.",
                    "A calm routine without extra complexity.",
                ),
            ),
            (
                ("جليسرين أو هيالورونيك", "glycerin or hyaluronic acid"),
                ("ترطيب يومي واضح.", "Straightforward daily hydration."),
            ),
            (
                ("واقي شمس يومي (لو النهار)", "daily sunscreen (daytime)"),
                (
                    "حماية من الشمس جزء من العناية العامة.",
                    "Sun protection is part of everyday care.",
                ),
            ),
            (
                ("قائمة مكوّنات قصيرة نسبيًا", "relatively short ingredient lists"),
                ("أسهل تتابعي اللي بيناسبكِ.", "Easier to track what suits you."),
            ),
        ],
        "sensitive": [
            (
                ("خالي من العطور / بارفان", "fragrance-free / no parfum"),
                (
                    "العطور من أشهر مهيجات البشرة الحساسة.",
                    "Fragrance is a common sensitizer.",
                ),
            ),
            (
                ("سيراميدات أو بانثينول", "ceramides or panthenol"),
                ("إحساس بهدوء الحاجز.", "A calmer barrier feel."),
            ),
            (
                ("قوام لطيف غير مقشّر قوي", "gentle non-harsh texture"),
                (
                    "تجنّبي التقشير القوي لو بشرتكِ متضايقة.",
                    "Skip strong exfoliation when skin feels reactive.",
                ),
            ),
            (
                ("اختبار بقعة صغيرة أولًا", "patch-test first"),
                (
                    "جرّبي على مساحة صغيرة قبل الاستخدام الكامل.",
                    "Try a small area before full use.",
                ),
            ),
        ],
        "unknown": [
            (
                ("ترطيب مناسب لنوع بشرتكِ", "hydration suited to your skin"),
                ("اختاري قوام مريح ليكي.", "Pick a texture that feels comfortable on you."),
            ),
            (
                ("خالي من العطور إن أمكن", "fragrance-free when possible"),
                ("العطور ممكن تهيّج بعض البشرات.", "Fragrance can bother some skins."),
            ),
            (
                ("قائمة مكوّنات واضحة على العبوة", "a clear on-pack ingredient list"),
                (
                    "عشان تقدري تفحصيها قبل الشراء.",
                    "So you can scan it before buying.",
                ),
            ),
            (
                ("تجنّب الادّعاءات الطبية القوية", "avoid strong medical-sounding claims"),
                (
                    "الفحص بيقرأ المكوّنات — مش تشخيص طبي.",
                    "The scan reads ingredients — it is not a medical diagnosis.",
                ),
            ),
        ],
    }
    return table.get(skin) or table["unknown"]


def _concern_rows(
    concern: str,
) -> list[tuple[tuple[str, str], tuple[str, str]]]:
    """concern overlays."""
    table: dict[str, list[tuple[tuple[str, str], tuple[str, str]]]] = {
        "acne": [
            (
                (
                    "ساليسيليك أو بنزويل بحذر",
                    "salicylic acid or benzoyl peroxide (cautiously)",
                ),
                ("ابدئي بتركيز منخفض وراقبي الراحة.", "Start low and watch comfort."),
            ),
        ],
        "pigmentation": [
            (
                ("نياسيناميد / فيتامين C لطيف", "niacinamide / gentle vitamin C"),
                (
                    "ادوري على صيغ لطيفة مش قاسية.",
                    "Look for gentle formulas, not harsh ones.",
                ),
            ),
        ],
        "dryness": [
            (
                ("سيراميدات + مرطب أغنى", "ceramides + richer cream"),
                (
                    "زودي الترطيب لو بشرتكِ ناشفة.",
                    "Add richer moisture if skin feels dry.",
                ),
            ),
        ],
        "aging": [
            (
                ("ريتينويد لطيف بالليل + واقي شمس", "gentle retinoid at night + sunscreen"),
                ("التدريج مهم جدًا.", "Slow introduction matters."),
            ),
        ],
        "redness": [
            (
                ("خالي من العطور والكحول المجفّف", "no fragrance or drying alcohol"),
                ("قلّلي المهيجات الشائعة.", "Cut common irritants."),
            ),
        ],
    }
    return table.get(concern) or []


def _watch_out_from_flags(
    harmful_ingredients: list[Any] | None,
    *,
    arabic: bool,
) -> list[str]:
    blob_parts: list[str] = []
    for item in harmful_ingredients or []:
        if isinstance(item, dict):
            blob_parts.append(str(item.get("name") or ""))
            blob_parts.append(str(item.get("reason") or ""))
        else:
            blob_parts.append(str(item))
    blob = " ".join(blob_parts).casefold()
    seen: set[str] = set()
    out: list[str] = []
    for needle, ar, en in _FLAG_WATCH:
        if needle in blob:
            label = ar if arabic else en
            if label not in seen:
                seen.add(label)
                out.append(label)
    return out


def guidance_for_category(
    category: str,
    skin_type: str,
    concerns: list[Any] | None = None,
    *,
    language: str = "ar",
) -> dict[str, Any]:
    """Pure table lookup for a product category (prompt 27A entry point)."""
    return build_scan_guidance(
        skin_type=skin_type,
        concerns=concerns,
        harmful_ingredients=None,
        category=category,
        language=language,
    )


def build_scan_guidance(
    *,
    skin_type: str | None,
    concerns: list[Any] | None = None,
    harmful_ingredients: list[Any] | None = None,
    allergies: list[Any] | None = None,
    category: str | None = "general",
    language: str = "ar",
) -> dict[str, Any]:
    """Build deterministic guidance for a scan / history reopen."""
    arabic = _arabic(language)
    skin = _norm_skin(skin_type)
    cat = _norm_category(category)
    concern_keys = _norm_concerns(concerns)

    look_for: list[dict[str, str]] = []
    seen_types: set[str] = set()

    def _add(type_ar: str, type_en: str, why_ar: str, why_en: str) -> None:
        label = type_ar if arabic else type_en
        key = label.casefold()
        if key in seen_types:
            return
        seen_types.add(key)
        look_for.append(
            {
                "ingredient_type": label,
                "why": why_ar if arabic else why_en,
            }
        )

    nudge = _CATEGORY_NUDGE.get(cat)
    if nudge:
        _add(*nudge)

    for (type_ar, type_en), (why_ar, why_en) in _skin_look_for_rows(skin):
        _add(type_ar, type_en, why_ar, why_en)
        if len(look_for) >= 5:
            break

    if len(look_for) < 5:
        for concern in concern_keys:
            for (type_ar, type_en), (why_ar, why_en) in _concern_rows(concern):
                _add(type_ar, type_en, why_ar, why_en)
                if len(look_for) >= 5:
                    break
            if len(look_for) >= 5:
                break

    if len(look_for) < 3:
        for (type_ar, type_en), (why_ar, why_en) in _skin_look_for_rows("unknown"):
            _add(type_ar, type_en, why_ar, why_en)
            if len(look_for) >= 3:
                break

    # Never return empty look_for (PROMPT 46 Part C).
    if len(look_for) < 2:
        _add(
            "مكوّنات واضحة على العبوة",
            "clear on-pack ingredients",
            "عشان تقدري تفحصيها قبل الاستخدام.",
            "So you can scan before using.",
        )
        _add(
            "قوام مريح على بشرتكِ",
            "a texture that feels comfortable",
            "من غير إحساس ثقل أو شد زيادة.",
            "Without a heavy or tight feel.",
        )

    watch_out = _watch_out_from_flags(harmful_ingredients, arabic=arabic)
    for allergy in allergies or []:
        label = str(allergy or "").strip()
        if not label:
            continue
        caution = (
            f"حساسية مسجّلة عندكِ: {label}"
            if arabic
            else f"Listed sensitivity: {label}"
        )
        if caution not in watch_out:
            watch_out.append(caution)

    tip_pair = _TEXTURE_TIP.get(skin, _TEXTURE_GENERIC)
    disc = _DISCLAIMER
    if nudge:
        why = nudge[3] if not arabic else nudge[2]
    else:
        why = (
            "فئة عامة — اختاري مكوّنات واضحة وافحصي المنتج."
            if arabic
            else "General category — pick clear ingredients and scan the product."
        )
    scan_next = (
        "لما تلاقي منتج مناسب، امسحيه في التطبيق قبل ما تضيفه للروتين."
        if arabic
        else "When you find a product that fits, scan it in the app before adding it to your routine."
    )

    return {
        "look_for": look_for[:5],
        "watch_out": watch_out,
        "texture_tip": tip_pair[0] if arabic else tip_pair[1],
        "disclaimer": disc[0] if arabic else disc[1],
        "category": cat,
        "why": why,
        "scan_next": scan_next,
    }


def guidance_contains_banned_brand(guidance: dict[str, Any]) -> list[str]:
    """Return banned needles found anywhere in guidance text (for tests)."""
    parts: list[str] = []
    for item in guidance.get("look_for") or []:
        if isinstance(item, dict):
            parts.append(str(item.get("ingredient_type") or ""))
            parts.append(str(item.get("why") or ""))
        else:
            parts.append(str(item))
    for item in guidance.get("watch_out") or []:
        parts.append(str(item))
    parts.append(str(guidance.get("texture_tip") or ""))
    parts.append(str(guidance.get("disclaimer") or ""))
    parts.append(str(guidance.get("why") or ""))
    parts.append(str(guidance.get("scan_next") or ""))
    blob = " ".join(parts).casefold()
    return [n for n in BANNED_BRAND_NEEDLES if n in blob]
