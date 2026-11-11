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
    "اختاري القوام اللي بيريح بشرتك، وافحصي المكوّنات قبل الشراء.",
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
        "غسول لطيف",
        "gentle cleanser",
        "بيشيل الأوساخ والزيوت من غير ما يسيّب شد على البشرة.",
        "Lifts dirt and oil without leaving skin feeling tight.",
    ),
    "moisturizers_barrier": (
        "مرطب يناسب نوع بشرتك",
        "moisturizer matched to your skin",
        "بيرطّب الطبقة السطحية وبيقلل إحساس الشد على مدار اليوم.",
        "Hydrates the surface and eases tightness through the day.",
    ),
    "sun_care": (
        "واقي شمس يومي SPF 30 أو أعلى",
        "daily sunscreen SPF 30 or higher",
        "التعرّض للأشعة فوق البنفسجية (UV) هو محرّك أساسي للبقع وبهتان البشرة.",
        "UV exposure is a main driver of dark spots and skin dullness.",
    ),
    "serums_treatments": (
        "سيروم بتركيز هادي في البداية",
        "serum actives started gently",
        "البداية الهادية بتقلل فرصة التهيّج لما تجرّبي نشط جديد.",
        "A gentle start lowers the chance of irritation with a new active.",
    ),
    "exfoliators": (
        "تقشير لطيف مش يومي بالضرورة",
        "gentle exfoliation — not necessarily daily",
        "التقشير المتباعد بيساعد على نعومة الملمس من غير إجهاد البشرة.",
        "Spaced refining helps smoother feel without overworking skin.",
    ),
    "toners_mists": (
        "تونر مرطّب بسيط",
        "simple hydrating toner",
        "بيرطّب بعد الغسول من غير ما يعتمد على كحول حاد.",
        "Adds a light hydration step after cleansing without harsh alcohol.",
    ),
    "masks_extras": (
        "ماسك مرطّب أو مهدّئ من وقت للتاني",
        "occasional hydrating or calming mask",
        "بيكمّل الروتين اليومي في أيام الراحة من غير ما يبدّله.",
        "Supports daily care on rest days without replacing it.",
    ),
    "eye_care": (
        "كريم عين لطيف بدون عطور قوية",
        "gentle eye cream without strong fragrance",
        "المنطقة دي أرق، فالصيغ الهادية أقل عرضة تهيّج.",
        "This thinner area stays calmer with gentle, low-scent formulas.",
    ),
    "general": (
        "مكوّنات واضحة على العبوة",
        "clear on-pack ingredients",
        "عشان تقدري تفحصي الليست قبل الشراء.",
        "So you can scan the list before you buy.",
    ),
}

# Rinse-off categories must not receive leave-on ingredient bullets (PROMPT 46D).
_RINSE_OFF_CATEGORIES: frozenset[str] = frozenset({"cleansers_removers"})
_LEAVE_ON_CATEGORIES: frozenset[str] = frozenset(
    {
        "toners_mists",
        "serums_treatments",
        "exfoliators",
        "moisturizers_barrier",
        "sun_care",
        "eye_care",
        "masks_extras",
        "general",
    }
)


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
    from lib.services.concern_normalize import normalize_concerns

    # Prefer canonical English codes (PROMPT 46B). Keep unknown tokens as-is
    # only when they already look like short English keys used by guidance maps.
    codes = normalize_concerns(list(concerns or []))
    if codes:
        return codes
    out: list[str] = []
    for item in concerns or []:
        key = str(item or "").strip().lower().replace(" ", "_")
        if key and key.isascii() and key not in out:
            out.append(key)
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
                    "بيساعد على مظهر المسام وتنظيم الإحساس باللمعان.",
                    "Helps with the look of pores and shine feel.",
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
                    "بتدعم إحساس نعومة البشرة بالترطيب.",
                    "Support a comfortable, moisturized skin feel.",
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
                ("إحساس بهدوء ونعومة.", "A calmer, softer skin feel."),
            ),
            (
                ("قوام لطيف غير مقشّر قوي", "gentle non-harsh texture"),
                (
                    "تجنّبي التقشير القوي لو بشرتك متضايقة.",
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
                ("ترطيب مناسب لنوع بشرتك", "hydration suited to your skin"),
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
                    "زودي الترطيب لو بشرتك ناشفة.",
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


# Extra category-only bullets (PROMPT 46C) — reviewed in docs/EXPERT_REVIEW.md.
_CATEGORY_EXTRA: dict[str, list[tuple[str, str, str, str]]] = {
    "cleansers_removers": [
        (
            "غسول كريمي أو جل لطيف",
            "creamy or gentle gel cleanser",
            "ينضّف وبيرطب إحساس البشرة في نفس الوقت.",
            "Cleanses while keeping skin comfortable.",
        ),
        (
            "من غير كبريتات قاسية لو بشرتك ناشفة",
            "without harsh sulfates if skin feels dry",
            "المنظفات القوية ممكن تنشّف زيادة.",
            "Strong cleansers can leave skin feeling stripped.",
        ),
    ],
    "toners_mists": [
        (
            "تونر فيه مرطبات زي الجليسرين",
            "toner with humectants like glycerin",
            "بيرطّب من غير ما يلمّع زيادة.",
            "Hydrates without a sticky finish.",
        ),
        (
            "رذاذ مهدّئ للاستخدام حسب الحاجة",
            "calming mist as needed",
            "مش بديل عن المرطب.",
            "Not a substitute for moisturizer.",
        ),
    ],
    "serums_treatments": [
        (
            "سيروم واحد جديد في المرة",
            "one new serum at a time",
            "عشان تعرفي إيه اللي ناسبك.",
            "So you can tell what suits you.",
        ),
        (
            "بدايات هادية بالليل",
            "gentle evening starts",
            "الليل أهدى لو في إحساس دفء خفيف.",
            "Evenings are calmer if you feel a mild warmth.",
        ),
    ],
    "exfoliators": [
        (
            "تقشير مرتين في الأسبوع كبداية",
            "exfoliate about twice a week to start",
            "زوّدي بس لو بشرتك مرتاحة.",
            "Increase only if skin stays comfortable.",
        ),
        (
            "صيغ لطيفة مش مقشّرة بقوة كل ليلة",
            "mild formulas — not a strong nightly peel",
            "التقشير اليومي القوي ممكن يضايق.",
            "Strong daily peeling can bother skin.",
        ),
    ],
    "moisturizers_barrier": [
        (
            "مرطب فيه سيراميدات أو بانثينول",
            "moisturizer with ceramides or panthenol",
            "بيدعم إحساس نعومة البشرة.",
            "Supports a soft, comfortable skin feel.",
        ),
        (
            "طبقة مرطب بعد السيروم",
            "moisturizer layered after serum",
            "بيحبس الترطيب أحسن.",
            "Helps lock in hydration.",
        ),
    ],
    "sun_care": [
        (
            "واقي شمس واسع الطيف مع حماية UVA",
            "broad-spectrum sunscreen with UVA protection",
            "يغطي UVA و UVB حسب المكتوب على العبوة.",
            "Covers UVA and UVB as labeled on pack.",
        ),
        (
            "قوام ترتاحي بيه كل يوم",
            "a texture you will actually wear daily",
            "الاستمرار أهم من القوام التقيل.",
            "Consistency matters more than a heavy feel.",
        ),
        (
            "إعادة وضع في النهار لو هتكوني برّه",
            "reapply outdoors during the day",
            "حسب تعليمات العبوة.",
            "Follow the on-pack directions.",
        ),
    ],
    "eye_care": [
        (
            "قوام خفيف حول العين",
            "light texture around the eyes",
            "المنطقة دي أرق من باقي الوجه.",
            "This area is thinner than the rest of the face.",
        ),
        (
            "من غير عطور قوية",
            "without strong fragrance",
            "العطور ممكن تهيّج حوالين العين.",
            "Fragrance can bother the eye area.",
        ),
    ],
    "masks_extras": [
        (
            "ماسك مرطّب مرة أو مرتين في الأسبوع",
            "hydrating mask once or twice a week",
            "مش كل ليلة.",
            "Not every night.",
        ),
        (
            "اشطفي كويس بعد الماسك",
            "rinse well after the mask",
            "عشان مفيش بقايا تهيّج.",
            "So leftover product does not linger.",
        ),
    ],
    "general": [
        (
            "مكوّنات واضحة على العبوة",
            "clear on-pack ingredients",
            "عشان تقدري تفحصيها قبل الاستخدام.",
            "So you can scan before using.",
        ),
        (
            "قوام مريح على بشرتك",
            "a texture that feels comfortable",
            "من غير إحساس ثقل أو شد زيادة.",
            "Without a heavy or tight feel.",
        ),
    ],
}



def _bullet(
    type_ar: str,
    type_en: str,
    why_ar: str,
    why_en: str,
    *,
    categories: list[str],
    concept: str,
    skin_types: list[str] | None = None,
    concerns: list[str] | None = None,
    product_use: str = "*",
    priority: int = 0,
) -> dict[str, Any]:
    return {
        "type_ar": type_ar,
        "type_en": type_en,
        "why_ar": why_ar,
        "why_en": why_en,
        "categories": list(categories),
        "skin_types": list(skin_types) if skin_types is not None else ["*"],
        "concerns": list(concerns) if concerns is not None else [],
        "product_use": product_use,
        "concept": concept,
        "priority": int(priority),
    }


def _default_use_for_category(cat: str) -> str:
    if cat in _RINSE_OFF_CATEGORIES:
        return "rinse_off"
    if cat in _LEAVE_ON_CATEGORIES:
        return "leave_on"
    return "*"


_CATEGORY_NUDGE_META: dict[str, tuple[str, int]] = {
    "cleansers_removers": ("gentle_cleanser", 10),
    "moisturizers_barrier": ("moisturizer_match", 10),
    "sun_care": ("spf30", 20),
    "serums_treatments": ("serum_gentle_start", 10),
    "exfoliators": ("exfoliate_spaced", 10),
    "toners_mists": ("toner_hydrating", 10),
    "masks_extras": ("mask_occasional", 10),
    "eye_care": ("eye_cream_gentle", 10),
    "general": ("clear_ingredients", 5),
}

_CATEGORY_EXTRA_META: dict[str, list[tuple[str, int]]] = {
    "cleansers_removers": [("cleanser_texture", 10), ("no_harsh_sulfates", 10)],
    "toners_mists": [("toner_humectant", 10), ("calming_mist", 10)],
    "serums_treatments": [("one_serum", 10), ("evening_start", 10)],
    "exfoliators": [("exfoliate_twice", 10), ("mild_exfoliant", 10)],
    "moisturizers_barrier": [("ceramides", 15), ("layer_after_serum", 10)],
    "sun_care": [("broad_spectrum", 15), ("texture_daily", 10), ("reapply_outdoors", 10)],
    "eye_care": [("eye_texture_light", 10), ("fragrance_free", 10)],
    "masks_extras": [("mask_weekly", 10), ("rinse_mask", 10)],
    "general": [("clear_ingredients", 5), ("texture_comfortable", 5)],
}

# PROMPT 46E — skin × category tagged bullets (concept unique within look_for).
# Listed in docs/EXPERT_REVIEW.md / docs/GUIDANCE_BULLETS.md.
_SKIN_CAT_BULLETS: list[dict[str, Any]] = [
    # --- oily ---
    dict(concept="niacinamide_shine", categories=["serums_treatments", "moisturizers_barrier", "toners_mists"], skin_types=["oily"], product_use="leave_on", priority=10,
         type_ar="نياسيناميد", type_en="niacinamide",
         why_ar="بيساعد على مظهر المسام وتنظيم الإحساس باللمعان.", why_en="Helps with the look of pores and shine feel."),
    dict(concept="humectant_light", categories=["serums_treatments", "moisturizers_barrier", "toners_mists"], skin_types=["oily"], product_use="leave_on", priority=10,
         type_ar="مرطبات خفيفة زي الجليسرين", type_en="light humectants like glycerin",
         why_ar="ترطيب من غير قوام تقيل.", why_en="Hydration without a heavy feel."),
    dict(concept="texture_gel_lotion", categories=["moisturizers_barrier", "serums_treatments", "sun_care"], skin_types=["oily"], product_use="leave_on", priority=10,
         type_ar="قوام جل / لوشن خفيف", type_en="gel / light lotion textures",
         why_ar="أقل عرضة يحسّس باللزوجة على البشرة الدهنية.", why_en="Less likely to feel greasy on oily skin."),
    dict(concept="cleanser_gel_foam", categories=["cleansers_removers"], skin_types=["oily"], product_use="rinse_off", priority=12,
         type_ar="قوام جل أو رغوي ينضّف كويس من غير قسوة", type_en="gel or foaming texture that rinses clean but is not harsh",
         why_ar="ينضّف اللمعان من غير ما يسيّب شد.", why_en="Clears shine without leaving a tight feel."),
    dict(concept="sunscreen_fluid", categories=["sun_care"], skin_types=["oily"], product_use="leave_on", priority=12,
         type_ar="قوام جل أو فلويد خفيف", type_en="light gel or fluid texture",
         why_ar="أسهل تلبسيه كل يوم من غير إحساس ثقل.", why_en="Easier to wear daily without a heavy feel."),
    dict(concept="mask_light_clay", categories=["masks_extras"], skin_types=["oily"], product_use="leave_on", priority=10,
         type_ar="ماسك طيني لطيف من وقت للتاني", type_en="occasional gentle clay-style mask",
         why_ar="للتوازن من غير ما ينشّف زيادة.", why_en="For balance without over-drying."),
    # --- dry ---
    dict(concept="ceramides", categories=["moisturizers_barrier", "serums_treatments", "toners_mists"], skin_types=["dry"], product_use="leave_on", priority=15,
         type_ar="سيراميدات", type_en="ceramides",
         why_ar="بتدعم إحساس نعومة البشرة بالترطيب.", why_en="Support a comfortable, moisturized skin feel."),
    dict(concept="ha_glycerin", categories=["moisturizers_barrier", "serums_treatments", "toners_mists", "eye_care"], skin_types=["dry"], product_use="leave_on", priority=12,
         type_ar="هيالورونيك أسيد / جليسرين", type_en="hyaluronic acid / glycerin",
         why_ar="يسحب الرطوبة للطبقة السطحية.", why_en="Draws moisture to the surface layers."),
    dict(concept="texture_cream_balm", categories=["moisturizers_barrier"], skin_types=["dry"], product_use="leave_on", priority=12,
         type_ar="قوام كريمي أو بلسم", type_en="cream or balm textures",
         why_ar="بيحبس الترطيب أحسن للبشرة الجافة.", why_en="Helps hold moisture on dry skin."),
    dict(concept="cleanser_creamy", categories=["cleansers_removers"], skin_types=["dry"], product_use="rinse_off", priority=12,
         type_ar="غسول كريمي مش منشّف", type_en="creamy cleanser that does not strip",
         why_ar="ينضّف وبيريح الإحساس بالشد.", why_en="Cleanses while easing that tight feel."),
    dict(concept="sunscreen_creamy", categories=["sun_care"], skin_types=["dry"], product_use="leave_on", priority=12,
         type_ar="قوام كريمي مريح", type_en="creamy, comfortable texture",
         why_ar="أقل عرضة يحسّس بجفاف بعد الاستخدام.", why_en="Less likely to feel drying after use."),
    dict(concept="eye_richer", categories=["eye_care"], skin_types=["dry"], product_use="leave_on", priority=12,
         type_ar="قوام كريمي أغنى حول العين", type_en="richer cream texture around the eyes",
         why_ar="بيرطّب المنطقة الأرق من غير ريحة قوية.", why_en="Hydrates the thinner area without a strong scent."),
    # --- combination ---
    dict(concept="niacinamide_mixed", categories=["serums_treatments", "moisturizers_barrier"], skin_types=["combination"], product_use="leave_on", priority=10,
         type_ar="نياسيناميد", type_en="niacinamide",
         why_ar="مناسب لمناطق الدهنية والجافة مع بعض.", why_en="Often suits mixed oily and dry areas."),
    dict(concept="moisturizer_balanced", categories=["moisturizers_barrier"], skin_types=["combination"], product_use="leave_on", priority=12,
         type_ar="مرطب متوازن القوام", type_en="balanced-texture moisturizer",
         why_ar="لا تقيل أوي ولا خفيف زيادة.", why_en="Neither too heavy nor too thin."),
    dict(concept="glycerin_panthenol", categories=["moisturizers_barrier", "toners_mists", "serums_treatments"], skin_types=["combination"], product_use="leave_on", priority=10,
         type_ar="جليسرين / بانثينول", type_en="glycerin / panthenol",
         why_ar="ترطيب لطيف على طول اليوم.", why_en="Gentle all-day hydration feel."),
    dict(concept="fragrance_free", categories=["moisturizers_barrier", "cleansers_removers", "toners_mists", "serums_treatments", "sun_care", "eye_care", "exfoliators", "masks_extras"], skin_types=["combination"], product_use="*", priority=18,
         type_ar="خالي من العطور إن أمكن", type_en="fragrance-free when possible",
         why_ar="أقل تهيّج للمناطق الحساسة.", why_en="Fewer scent-related irritants on reactive zones."),
    # --- normal ---
    dict(concept="hydration_simple", categories=["moisturizers_barrier", "serums_treatments", "toners_mists"], skin_types=["normal"], product_use="leave_on", priority=10,
         type_ar="ترطيب بسيط ثابت", type_en="simple steady hydration",
         why_ar="روتين هادي من غير تعقيد.", why_en="A calm routine without extra complexity."),
    dict(concept="ha_glycerin_normal", categories=["moisturizers_barrier", "serums_treatments", "toners_mists"], skin_types=["normal"], product_use="leave_on", priority=10,
         type_ar="جليسرين أو هيالورونيك", type_en="glycerin or hyaluronic acid",
         why_ar="ترطيب يومي واضح.", why_en="Straightforward daily hydration."),
    dict(concept="short_list", categories=["moisturizers_barrier", "serums_treatments", "cleansers_removers", "eye_care", "masks_extras", "exfoliators", "toners_mists", "sun_care"], skin_types=["normal"], product_use="*", priority=8,
         type_ar="قائمة مكوّنات قصيرة نسبيًا", type_en="relatively short ingredient lists",
         why_ar="أسهل تتابعي اللي بيناسبك.", why_en="Easier to track what suits you."),
    dict(concept="sunscreen_daily_habit", categories=["sun_care"], skin_types=["normal"], product_use="leave_on", priority=10,
         type_ar="واقي شمس يومي بقوام ترتاحي بيه", type_en="daily sunscreen in a texture you will wear",
         why_ar="الاستمرار أهم من القوام التقيل.", why_en="Consistency matters more than a heavy feel."),
    # --- sensitive ---
    dict(concept="fragrance_free", categories=["moisturizers_barrier", "cleansers_removers", "toners_mists", "serums_treatments", "sun_care", "eye_care", "exfoliators", "masks_extras"], skin_types=["sensitive"], product_use="*", priority=30,
         type_ar="خالي من العطور / بارفان", type_en="fragrance-free / no parfum",
         why_ar="العطور من أشهر مهيجات البشرة الحساسة.", why_en="Fragrance is a common sensitizer."),
    dict(concept="ceramides", categories=["moisturizers_barrier", "serums_treatments", "toners_mists"], skin_types=["sensitive"], product_use="leave_on", priority=14,
         type_ar="سيراميدات أو بانثينول", type_en="ceramides or panthenol",
         why_ar="إحساس بهدوء ونعومة.", why_en="A calmer, softer skin feel."),
    dict(concept="patch_test", categories=["serums_treatments", "exfoliators", "moisturizers_barrier", "eye_care", "masks_extras", "sun_care"], skin_types=["sensitive"], product_use="leave_on", priority=12,
         type_ar="اختبار بقعة صغيرة أولًا", type_en="patch-test first",
         why_ar="جرّبي على مساحة صغيرة قبل الاستخدام الكامل.", why_en="Try a small area before full use."),
    dict(concept="sunscreen_sensitive", categories=["sun_care"], skin_types=["sensitive"], product_use="leave_on", priority=14,
         type_ar="صيغة مناسبة للبشرة الحساسة", type_en="formula made for sensitive skin",
         why_ar="أقل عرضة تهيّج مع الاستخدام اليومي.", why_en="Less likely to bother skin with daily wear."),
    dict(concept="exfoliant_mild_sensitive", categories=["exfoliators"], skin_types=["sensitive"], product_use="leave_on", priority=14,
         type_ar="صيغة لطيفة مع اختبار بقعة أولًا", type_en="mild formula, patch-test first",
         why_ar="التقشير الهادئ أنسب لو البشرة متضايقة بسهولة.", why_en="A mild pace suits skin that reacts easily."),
    dict(concept="cleanser_simple_sensitive", categories=["cleansers_removers"], skin_types=["sensitive"], product_use="rinse_off", priority=12,
         type_ar="غسول بسيط ولطيف", type_en="simple mild cleanser",
         why_ar="ينضّف بهدوء من غير مهيجات زيادة.", why_en="Cleanses calmly without extra irritants."),
    # --- unknown ---
    dict(concept="hydration_suited", categories=["moisturizers_barrier", "serums_treatments", "toners_mists"], skin_types=["unknown"], product_use="leave_on", priority=8,
         type_ar="ترطيب مناسب لنوع بشرتك", type_en="hydration suited to your skin",
         why_ar="اختاري قوام مريح ليكي.", why_en="Pick a texture that feels comfortable on you."),
    dict(concept="fragrance_free", categories=["moisturizers_barrier", "cleansers_removers", "toners_mists", "serums_treatments", "sun_care", "eye_care", "exfoliators", "masks_extras"], skin_types=["unknown"], product_use="*", priority=18,
         type_ar="خالي من العطور إن أمكن", type_en="fragrance-free when possible",
         why_ar="العطور ممكن تهيّج بعض البشرات.", why_en="Fragrance can bother some skins."),
    dict(concept="clear_on_pack", categories=["moisturizers_barrier", "serums_treatments", "cleansers_removers", "sun_care", "eye_care", "exfoliators", "toners_mists", "masks_extras"], skin_types=["unknown"], product_use="*", priority=8,
         type_ar="قائمة مكوّنات واضحة على العبوة", type_en="a clear on-pack ingredient list",
         why_ar="عشان تقدري تفحصيها قبل الشراء.", why_en="So you can scan it before buying."),
]


def _skin_bullet_from_row(row: dict[str, Any]) -> dict[str, Any]:
    return _bullet(
        row["type_ar"],
        row["type_en"],
        row["why_ar"],
        row["why_en"],
        categories=list(row["categories"]),
        concept=str(row["concept"]),
        skin_types=list(row["skin_types"]),
        product_use=str(row.get("product_use") or "*"),
        priority=int(row.get("priority") or 0),
    )

# Concern-specific look_for (PROMPT 46D) — listed in docs/EXPERT_REVIEW.md.
_CONCERN_EXTRA: dict[str, list[tuple[str, str, str, str, list[str]]]] = {
    # type_ar, type_en, why_ar, why_en, categories
    "dullness": [
        (
            "مضادات أكسدة لطيفة زي فيتامين C هادي",
            "gentle antioxidants like mild vitamin C",
            "بتدعم مظهر أنضر مع الوقت من غير قسوة.",
            "Support a fresher look over time without harshness.",
            ["serums_treatments"],
        ),
        (
            "ترطيب خفيف ثابت تحت الواقي",
            "steady light hydration under sunscreen",
            "البشرة المرتّبة بتبين أنضر في الضوء.",
            "Well-hydrated skin often looks brighter in daylight.",
            ["serums_treatments", "moisturizers_barrier"],
        ),
    ],
    "acne": [
        (
            "ساليسيليك أو بنزويل بحذر وبتركيز منخفض",
            "salicylic acid or benzoyl peroxide — low and slow",
            "ابدئي بهدوء وراقبي الراحة قبل ما تزودي.",
            "Start gently and watch comfort before increasing.",
            ["serums_treatments", "exfoliators"],
        ),
        (
            "غسول لطيف مش قاسي مرتين في اليوم",
            "gentle cleanser twice a day — not harsh",
            "التنظيف الزائد ممكن يزوّد اللمعان والتهيّج.",
            "Over-cleansing can raise shine and irritation.",
            ["cleansers_removers"],
        ),
    ],
    "dryness": [
        (
            "سيراميدات أو بانثينول في المرطب",
            "ceramides or panthenol in moisturizer",
            "بيدعموا إحساس نعومة وراحة للبشرة الناشفة.",
            "Support a softer, more comfortable feel on dry skin.",
            ["moisturizers_barrier"],
        ),
        (
            "طبقة مرطب أغنى بالليل",
            "a richer moisturizer layer at night",
            "الليل فرصة للترطيب من غير شمس.",
            "Night is a good window for richer moisture without sun.",
            ["moisturizers_barrier"],
        ),
    ],
    "redness": [
        (
            "صيغ هادية من غير عطور وكحول مجفّف",
            "calm formulas without fragrance or drying alcohol",
            "بتقلل المهيجات الشائعة للاحمرار.",
            "Cuts common irritants linked with flush.",
            ["moisturizers_barrier", "cleansers_removers", "toners_mists"],
        ),
    ],
    "sensitivity": [
        (
            "قائمة مكوّنات قصيرة نسبيًا",
            "relatively short ingredient lists",
            "أقل تعقيد يعني أسهل تتابعي اللي يناسبك.",
            "Less complexity makes it easier to track what suits you.",
            ["moisturizers_barrier", "cleansers_removers", "serums_treatments"],
        ),
        (
            "اختبار بقعة صغيرة قبل الاستخدام الكامل",
            "patch-test before full-face use",
            "البشرة الحساسة بتستفيد من التجريب الهادئ.",
            "Reactive skin benefits from a calm trial first.",
            ["serums_treatments", "exfoliators", "moisturizers_barrier"],
        ),
    ],
    "dark_circles": [
        (
            "كريم عين خفيف مرطّب",
            "light hydrating eye cream",
            "الترطيب حوالين العين بيليّن مظهر الظل.",
            "Hydration around the eyes softens the look of shadows.",
            ["eye_care"],
        ),
        (
            "من غير عطور قوية حول العين",
            "no strong fragrance around the eyes",
            "المنطقة دي أسهل تتهيّج من الريحة.",
            "This area is quicker to react to scent.",
            ["eye_care"],
        ),
    ],
    "fine_lines": [
        (
            "ريتينويد لطيف بالليل مع واقي شمس الصبح",
            "gentle retinoid at night with morning sunscreen",
            "التدريج مهم وواقي الشمس جزء من الخطة.",
            "Slow introduction matters, and sunscreen is part of the plan.",
            ["serums_treatments", "sun_care"],
        ),
        (
            "ترطيب ثابت جنب أي نشط",
            "steady moisturizer beside any active",
            "بيقلل إحساس الجفاف مع الاستخدام.",
            "Helps reduce dry feel while you use an active.",
            ["moisturizers_barrier", "serums_treatments"],
        ),
    ],
    "pigmentation": [
        (
            "نياسيناميد أو فيتامين C لطيف",
            "niacinamide or gentle vitamin C",
            "ادوري على صيغ هادية مش قاسية.",
            "Look for gentle formulas, not harsh ones.",
            ["serums_treatments"],
        ),
    ],
}




def _semantic_concept(concern: str, type_en: str, *, fallback: str) -> str:
    """Map near-duplicate concern bullets onto shared concept keys (PROMPT 46E)."""
    low = (type_en or "").casefold()
    if "fragrance" in low or "parfum" in low or "عطر" in low:
        return "fragrance_free"
    if "ceramide" in low or "panthenol" in low and "moisturizer" in low:
        return "ceramides"
    if "ceramide" in low:
        return "ceramides"
    if "salicylic" in low or "benzoyl" in low:
        return "acne_bha_bpo"
    if "patch-test" in low or "patch test" in low:
        return "patch_test"
    if "spf" in low and "30" in low:
        return "spf30"
    if "broad-spectrum" in low or "uva" in low:
        return "broad_spectrum"
    return fallback


def _tagged_bullet_catalog() -> list[dict[str, Any]]:
    """All look_for candidates with category + skin + concept tags (PROMPT 46E)."""
    out: list[dict[str, Any]] = []
    for cat, nudge in _CATEGORY_NUDGE.items():
        concept, prio = _CATEGORY_NUDGE_META.get(cat, (f"nudge_{cat}", 5))
        out.append(
            _bullet(
                *nudge,
                categories=[cat],
                concept=concept,
                skin_types=["*"],
                product_use=_default_use_for_category(cat),
                priority=prio,
            )
        )
    for cat, extras in _CATEGORY_EXTRA.items():
        metas = _CATEGORY_EXTRA_META.get(cat) or [
            (f"extra_{cat}_{i}", 5) for i in range(len(extras))
        ]
        use = _default_use_for_category(cat)
        for i, row in enumerate(extras):
            concept, prio = metas[i] if i < len(metas) else (f"extra_{cat}_{i}", 5)
            out.append(
                _bullet(
                    *row,
                    categories=[cat],
                    concept=concept,
                    skin_types=["*"],
                    product_use=use,
                    priority=prio,
                )
            )
    for row in _SKIN_CAT_BULLETS:
        out.append(_skin_bullet_from_row(row))
    # Concern overlays (PROMPT 46D/46E).
    for concern, rows in {
        "acne": _concern_rows("acne"),
        "pigmentation": _concern_rows("pigmentation"),
        "dryness": _concern_rows("dryness"),
        "aging": _concern_rows("aging"),
        "redness": _concern_rows("redness"),
    }.items():
        concern_cats = {
            "acne": ["serums_treatments", "cleansers_removers", "exfoliators"],
            "pigmentation": ["serums_treatments", "sun_care"],
            "dryness": ["moisturizers_barrier", "masks_extras"],
            "aging": ["serums_treatments", "eye_care", "sun_care"],
            "redness": ["moisturizers_barrier", "cleansers_removers", "toners_mists"],
        }.get(concern, ["general"])
        for (type_ar, type_en), (why_ar, why_en) in rows:
            tag = "fine_lines" if concern == "aging" else concern
            for cat in concern_cats:
                concept = _semantic_concept(tag, type_en, fallback=f"concern_{tag}_{cat}")
                out.append(
                    _bullet(
                        type_ar,
                        type_en,
                        why_ar,
                        why_en,
                        categories=[cat],
                        concept=concept,
                        skin_types=["*"],
                        concerns=[tag],
                        product_use=_default_use_for_category(cat),
                        priority=12,
                    )
                )
    for concern, rows in _CONCERN_EXTRA.items():
        for type_ar, type_en, why_ar, why_en, cats in rows:
            for cat in cats:
                concept = _semantic_concept(
                    concern, type_en, fallback=f"concern_extra_{concern}_{cat}_{type_en[:24]}"
                )
                out.append(
                    _bullet(
                        type_ar,
                        type_en,
                        why_ar,
                        why_en,
                        categories=[cat],
                        concept=concept,
                        skin_types=["*"],
                        concerns=[concern],
                        product_use=_default_use_for_category(cat),
                        priority=14,
                    )
                )
    return out


def _bullet_matches(
    bullet: dict[str, Any],
    *,
    category: str,
    skin: str,
    active_concerns: list[str] | None = None,
) -> bool:
    cats = [str(c) for c in (bullet.get("categories") or [])]
    skins = [str(s) for s in (bullet.get("skin_types") or ["*"])]
    cat_ok = "*" in cats or category in cats
    skin_ok = "*" in skins or skin in skins
    needed = [str(c) for c in (bullet.get("concerns") or [])]
    if needed:
        active = {str(c) for c in (active_concerns or [])}
        if not active.intersection(needed):
            return False
    use = str(bullet.get("product_use") or "*")
    if use != "*":
        if category in _RINSE_OFF_CATEGORIES and use == "leave_on":
            return False
        if category in _LEAVE_ON_CATEGORIES and use == "rinse_off":
            return False
    return cat_ok and skin_ok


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
    seen_concepts: dict[str, int] = {}

    def _add_from_tagged(bullet: dict[str, Any]) -> None:
        label = bullet["type_ar"] if arabic else bullet["type_en"]
        why = bullet["why_ar"] if arabic else bullet["why_en"]
        concept = str(bullet.get("concept") or label.casefold())
        prio = int(bullet.get("priority") or 0)
        # Unique concepts — keep stricter (higher priority) (PROMPT 46E).
        if concept in seen_concepts:
            if prio <= seen_concepts[concept]:
                return
            # Replace prior weaker bullet with same concept.
            look_for[:] = [x for x in look_for if x.get("concept") != concept]
        key = label.casefold()
        if key in seen_types and concept in seen_concepts and prio <= seen_concepts.get(concept, 0):
            return
        seen_types.add(key)
        seen_concepts[concept] = prio
        look_for.append({"ingredient_type": label, "why": why, "concept": concept})

    # Prefer concern-tagged, then category-only, then skin-matched (PROMPT 46E).
    catalog = _tagged_bullet_catalog()
    matched = [
        b
        for b in catalog
        if _bullet_matches(
            b, category=cat, skin=skin, active_concerns=concern_keys
        )
    ]
    # Sort by priority desc so stricter fragrance / SPF win when concepts collide.
    matched.sort(key=lambda b: int(b.get("priority") or 0), reverse=True)
    concern_first = [b for b in matched if b.get("concerns")]
    category_only = [
        b
        for b in matched
        if not b.get("concerns") and cat in (b.get("categories") or [])
    ]
    rest = [b for b in matched if b not in concern_first and b not in category_only]
    for bullet in concern_first + category_only + rest:
        _add_from_tagged(bullet)
        if len(look_for) >= 5:
            break

    use = _default_use_for_category(cat)
    # Category floor — never borrow another category's only-tagged bullets.
    if len(look_for) < 4:
        metas = _CATEGORY_EXTRA_META.get(cat) or []
        for i, row in enumerate(_CATEGORY_EXTRA.get(cat) or _CATEGORY_EXTRA["general"]):
            concept, prio = metas[i] if i < len(metas) else (f"floor_{cat}_{i}", 5)
            _add_from_tagged(
                _bullet(
                    *row,
                    categories=[cat],
                    concept=concept,
                    skin_types=["*"],
                    product_use=use,
                    priority=prio,
                )
            )
            if len(look_for) >= 4:
                break
    if len(look_for) < 4:
        nudge = _CATEGORY_NUDGE.get(cat) or _CATEGORY_NUDGE["general"]
        concept, prio = _CATEGORY_NUDGE_META.get(cat, (f"nudge_{cat}", 5))
        _add_from_tagged(
            _bullet(
                *nudge,
                categories=[cat],
                concept=concept,
                skin_types=["*"],
                product_use=use,
                priority=prio,
            )
        )
        for i, row in enumerate(_CATEGORY_EXTRA["general"]):
            _add_from_tagged(
                _bullet(
                    *row,
                    categories=[cat],
                    concept=f"general_floor_{i}",
                    skin_types=["*"],
                    product_use=use,
                    priority=5,
                )
            )
            if len(look_for) >= 4:
                break

    watch_out = _watch_out_from_flags(harmful_ingredients, arabic=arabic)
    for allergy in allergies or []:
        label = str(allergy or "").strip()
        if not label:
            continue
        caution = (
            f"حساسية مسجّلة عندك: {label}"
            if arabic
            else f"Listed sensitivity: {label}"
        )
        if caution not in watch_out:
            watch_out.append(caution)

    tip_pair = _TEXTURE_TIP.get(skin, _TEXTURE_GENERIC)
    disc = _DISCLAIMER
    nudge = _CATEGORY_NUDGE.get(cat)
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
