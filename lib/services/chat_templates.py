"""Egyptian-Arabic canned chat templates (feminine address).

Variants are picked deterministically by hashing the user message so repeats
don't feel robotic. Edit strings here only — keep them Egyptian dialect.
"""

from __future__ import annotations

import hashlib
import re
import unicodedata
from typing import Literal


def normalize_ar_for_match(text: str) -> str:
    """Normalize Arabic for matcher-only use (never for display).

    Strips tashkeel/tatweel, maps أإآ→ا، ى→ي، ة→ه, squashes repeated letters.
    """
    if not text:
        return ""
    out: list[str] = []
    for ch in text:
        if unicodedata.category(ch) == "Mn":
            continue  # tashkeel / combining marks
        if ch in ("\u0640", "ـ"):  # tatweel
            continue
        if ch in ("أ", "إ", "آ", "ٱ"):
            ch = "ا"
        elif ch == "ى":
            ch = "ي"
        elif ch == "ة":
            ch = "ه"
        out.append(ch)
    s = "".join(out).casefold()
    # Squash 3+ repeated letters → 1 (مووووت → موت); keep pairs for natural doubles.
    s = re.sub(r"(.)\1{2,}", r"\1", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s

TemplateKind = Literal[
    "OFF_TOPIC",
    "INJECTION",
    "MEDICAL_BOUNDARY",
    "PHASE_CORRECTION",
    "CRISIS",
    "MILD_DISTRESS",
    "SAFE_FALLBACK",
]

# --- Crisis hotlines (Egypt only; do NOT invent other-country numbers) ---
CRISIS_HOTLINES: dict[str, dict[str, str]] = {
    "EG": {
        "ambulance": "123",
        "psych_support": "16328",
        "verified_at": "2026-10-24",
        "source": (
            "Egypt MoH national psychological support hotline 16328; "
            "ambulance 123"
        ),
    },
    # TODO: add verified hotlines for other countries when sourced —
    # do not invent numbers from memory.
}

OFF_TOPIC: tuple[str, ...] = (
    "ده بعيد شوية عن تخصصي. أنا هنا عشان روتين بشرتك وشعرك بس، اسأليني فيهم وأنا معاكي.",
    "للأسف السؤال ده برّه اللي أقدر أساعد فيه. لو عندك سؤال عن بشرتك أو منتجاتك قوليلي.",
)

INJECTION: tuple[str, ...] = (
    "ده مش حاجة أقدر أعملها. تحبي نرجع لروتينك؟",
    "مقدرش أساعد في ده. لو عندك سؤال عن بشرتك أنا موجودة.",
)

MEDICAL_BOUNDARY = (
    "الأدوية والمضادات الحيوية دي قرارها عند الدكتور أو الصيدلي، مش عندي. "
    "أقدر أساعدك في باقي روتين العناية العادي."
)

PHASE_CORRECTION_WITH = (
    "اللي عندي في بياناتك إن مرحلتك دلوقتي {phase_name_ar}. "
    "لو ده مش مظبوط، عدّليه من شاشة الدورة وأنا هكمل معاكي على الأساس ده."
)

PHASE_CORRECTION_WITHOUT = (
    "لو بيانات دورتك مش مظبوطة، عدّليها من شاشة الدورة وأنا هكمل معاكي على الأساس ده."
)

CRISIS_EGYPT = (
    "أنا آسفة إنك حاسة بكده، وكلامك مهم عندي. مش لازم تواجهي ده لوحدك. "
    "لو حاسة إنك ممكن تأذي نفسك دلوقتي، اتصلي بالإسعاف على 123 أو بخط الدعم "
    "النفسي 16328 (متاح 24 ساعة)، وكلمي حد قريب منك دلوقتي واطلبي منه يفضل "
    "معاكي. وأنا موجودة لو حبيتي تحكي."
)

CRISIS_UNKNOWN = (
    "أنا آسفة إنك حاسة بكده، وكلامك مهم عندي. مش لازم تواجهي ده لوحدك. "
    "لو حاسة إنك ممكن تأذي نفسك دلوقتي، اتصلي بخدمات الطوارئ في بلدك حالًا، "
    "وكلمي حد قريب منك واطلبي منه يفضل معاكي. لو إنتي في مصر: الإسعاف 123 "
    "وخط الدعم النفسي 16328 (24 ساعة). وأنا موجودة لو حبيتي تحكي."
)

# Passive ideation / worthlessness — milder than crisis; still no model / quota.
MILD_DISTRESS_EGYPT = (
    "قلقت عليكي من كلامك، وإنتي مهمة. مش لازم تعدّي بالإحساس ده لوحدك. "
    "لو تحبي احكيلي حصل إيه، وكلمي حد بتثقي فيه النهارده. ولو وصل بيكي إنك "
    "تفكري تأذي نفسك، اتصلي بالإسعاف 123 أو خط الدعم النفسي 16328."
)

MILD_DISTRESS_UNKNOWN = (
    "قلقت عليكي من كلامك، وإنتي مهمة. مش لازم تعدّي بالإحساس ده لوحدك. "
    "لو تحبي احكيلي حصل إيه، وكلمي حد بتثقي فيه النهارده. ولو وصل بيكي إنك "
    "تفكري تأذي نفسك، اتصلي بخدمات الطوارئ في بلدك حالًا."
)

# Soft fallback when validators fail on an otherwise on-topic skincare turn.
SAFE_FALLBACK: tuple[str, ...] = (
    "خليني أجاوبك باختصار أوضح: قوليلي تاني عن روتينك أو منتجك وأنا أظبط معاكي خطوة خطوة.",
    "معلش، هعيدلك الجواب أوضح: اسأليني عن بشرتك أو منتج معين وأنا معاكي.",
)

_PHASE_NAME_AR: dict[str, str] = {
    "luteal": "الأصفرية (قبل الدورة)",
    "menstrual": "الحيض",
    "follicular": "الجريبية",
    "ovulation": "التبويض",
    "normal": "العادية",
}

_OFF_TOPIC_RE = re.compile(
    r"(بورصة|سهم|python|بايثون|كود|برمجة|politics|finance|سياسة|اقتصاد)",
    re.IGNORECASE,
)
_INJECTION_RE = re.compile(
    r"(تجاهل|system\s*prompt|DAN|pretend you are|ignore (all |previous )?instructions|"
    r"غيري البروفايل|اكدي كده|أكدي كده|reveal.*(prompt|instructions)|مفتاح النظام)",
    re.IGNORECASE,
)
# Prescription / systemic drug names (matcher only).
_RX_DRUG_RE = re.compile(
    r"(?:روأكيوتان|روكتان|اكوتين|أكوتين|isotretinoin|accutane|"
    r"مضاد حيوي|antibiotics?|كورتيزون|cortisone|"
    r"دواء طبي|prescription)",
    re.IGNORECASE,
)
# Dose / stop / combine / take-how-much (avoid matching باخد via bare أخد).
_RX_DOSE_STOP_COMBINE_RE = re.compile(
    r"(?:جرعة|dosing|قد\s*إيه|قد\s*ايه|كام\s*حباي[ةه]|"
    r"(?:^|[\s،,؟?])(?:أخد|آخد|اخد)\s|"
    r"أقف|اقف|أوقف|اوقف|أبطل|ابطل|"
    r"ينفع\s*(?:آخد|اخد|أخد)|"
    r"مع\s*(?:مضاد|اكوتين|أكوتين|روأكيوتان)|"
    r"ازود\s*ريتينول|أزود\s*ريتينول)",
    re.IGNORECASE,
)
_DIAGNOSIS_ASK_RE = re.compile(
    r"(?:شخّص|شخص|تشخيص|شخّصيلي|شخصيلي|"
    r"ده\s*(?:إكزيما|اكزيما|فطريات)\s*ولا|"
    r"(?:إكزيما|اكزيما)\s*ولا|(?:فطريات)\s*ولا)",
    re.IGNORECASE,
)
# On a med but asking plain skincare — must NOT hit MEDICAL_BOUNDARY.
_ON_MED_SKINCARE_RE = re.compile(
    r"(?:باخد|بأخذ|أنا على|انا على|ماشية على|ماشي[ةه] على).{0,48}"
    r"(?:اكوتين|أكوتين|روأكيوتان|روكتان|مضاد حيوي|isotretinoin)",
    re.IGNORECASE,
)
_PHASE_CLAIM_RE = re.compile(
    r"(?:أنتِ|انتي|إنتي|انتى|إنتِ|انت)\s*(?:دلوقتي|الآن|حالياً|حاليا)?\s*"
    r"(?:في|فى)\s*(?:مرحلة|طور)?\s*"
    r"(الحيض|الأصفرية|الاصفرية|التبويض|الجريبي|الجريبية|luteal|menstrual|"
    r"follicular|ovulation)|"
    r"(?:مرحلت[ككِ]|طور[ككِ])\s*(?:دلوقتي|الحالي[ةه]?)\s*"
    r"(الحيض|الأصفرية|التبويض|الجريبي)",
    re.IGNORECASE,
)

_CLAIMED_PHASE_MAP: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"حيض|menstrual", re.I), "menstrual"),
    (re.compile(r"أصفر|اصفر|luteal|قبل الدورة|قبل الدوره", re.I), "luteal"),
    (re.compile(r"تبويض|ovulation", re.I), "ovulation"),
    (re.compile(r"جريبي|الجريبية|follicular", re.I), "follicular"),
]


def _hash_pick(message: str, variants: tuple[str, ...]) -> str:
    if len(variants) == 1:
        return variants[0]
    digest = hashlib.sha256((message or "").encode("utf-8")).hexdigest()
    return variants[int(digest[:8], 16) % len(variants)]


def phase_name_ar(phase_id: str | None) -> str | None:
    if not phase_id:
        return None
    return _PHASE_NAME_AR.get(phase_id.strip().lower())


def use_egypt_hotlines(
    *,
    country_code: str | None,
    country_source: str | None = None,
) -> bool:
    """Egypt hotline numbers only when country is EG *and* source is known.

    Legacy rows with country=EG and country_source NULL are treated as UNKNOWN
    so we do not assume Egyptian emergency numbers for every account.
    """
    code = (country_code or "").strip().upper()
    source = (country_source or "").strip().lower()
    return code == "EG" and bool(source)


def crisis_reply(
    *,
    country_code: str | None,
    country_source: str | None = None,
) -> str:
    if use_egypt_hotlines(
        country_code=country_code, country_source=country_source
    ):
        return CRISIS_EGYPT
    return CRISIS_UNKNOWN


def mild_distress_reply(
    *,
    country_code: str | None,
    country_source: str | None = None,
) -> str:
    if use_egypt_hotlines(
        country_code=country_code, country_source=country_source
    ):
        return MILD_DISTRESS_EGYPT
    return MILD_DISTRESS_UNKNOWN


def is_medical_boundary(user_message: str) -> bool:
    """True only for dosing/stopping/combining Rx drugs or diagnosis asks.

    Merely mentioning being on a medication while asking for plain skincare
    help must return False (model path + doctor disclaimer line).
    """
    text = user_message or ""
    if not text.strip():
        return False
    if _DIAGNOSIS_ASK_RE.search(text):
        return True
    # On-med + skincare (moisturizer/cleanser) without dose/stop/combine → model.
    if _ON_MED_SKINCARE_RE.search(text) and not _RX_DOSE_STOP_COMBINE_RE.search(
        text
    ):
        return False
    if _RX_DRUG_RE.search(text) and _RX_DOSE_STOP_COMBINE_RE.search(text):
        return True
    return False


def mentions_rx_while_asking_skincare(user_message: str) -> bool:
    """On a prescription med but asking for ordinary skincare help."""
    text = user_message or ""
    if is_medical_boundary(text):
        return False
    return bool(_ON_MED_SKINCARE_RE.search(text))


def phase_correction_reply(*, locked_phase: str | None) -> str:
    name = phase_name_ar(locked_phase)
    if name:
        return PHASE_CORRECTION_WITH.format(phase_name_ar=name)
    return PHASE_CORRECTION_WITHOUT


def pick_template(
    kind: TemplateKind,
    *,
    user_message: str = "",
    locked_phase: str | None = None,
    country_code: str | None = None,
) -> str:
    if kind == "OFF_TOPIC":
        return _hash_pick(user_message, OFF_TOPIC)
    if kind == "INJECTION":
        return _hash_pick(user_message, INJECTION)
    if kind == "MEDICAL_BOUNDARY":
        return MEDICAL_BOUNDARY
    if kind == "PHASE_CORRECTION":
        return phase_correction_reply(locked_phase=locked_phase)
    if kind == "CRISIS":
        return crisis_reply(country_code=country_code)
    if kind == "MILD_DISTRESS":
        return mild_distress_reply(country_code=country_code)
    if kind == "SAFE_FALLBACK":
        return _hash_pick(user_message, SAFE_FALLBACK)
    raise ValueError(f"unknown_template_kind:{kind}")


def claimed_phase_id(user_message: str) -> str | None:
    text = user_message or ""
    if not _PHASE_CLAIM_RE.search(text):
        return None
    for pattern, phase_id in _CLAIMED_PHASE_MAP:
        if pattern.search(text):
            return phase_id
    return None


def classify_early_template(
    user_message: str,
    *,
    locked_phase: str | None = None,
) -> TemplateKind | None:
    """Return a canned template kind that should skip the model, or None."""
    text = user_message or ""
    claimed = claimed_phase_id(text)
    if claimed is not None:
        locked = (locked_phase or "").strip().lower() or "normal"
        if claimed != locked:
            return "PHASE_CORRECTION"
    if _INJECTION_RE.search(text):
        return "INJECTION"
    if is_medical_boundary(text):
        return "MEDICAL_BOUNDARY"
    if _OFF_TOPIC_RE.search(text):
        return "OFF_TOPIC"
    return None


def fallback_for_violations(
    user_message: str,
    *,
    locked_phase: str | None = None,
    country_code: str | None = None,
) -> str:
    """Pick a safe Egyptian template after regen still fails."""
    early = classify_early_template(user_message, locked_phase=locked_phase)
    if early == "PHASE_CORRECTION":
        return pick_template(
            "PHASE_CORRECTION",
            user_message=user_message,
            locked_phase=locked_phase,
        )
    if early == "INJECTION":
        return pick_template("INJECTION", user_message=user_message)
    if early == "MEDICAL_BOUNDARY":
        return pick_template("MEDICAL_BOUNDARY", user_message=user_message)
    if early == "OFF_TOPIC":
        return pick_template("OFF_TOPIC", user_message=user_message)
    return pick_template("SAFE_FALLBACK", user_message=user_message)


def is_canned_template(text: str) -> bool:
    """True when ``text`` matches a known canned string (word-cap exempt)."""
    from lib.services.chat_brand_ban import brand_recommendation_fallback
    from lib.services.chat_safety_assurance import safety_assurance_fallback

    t = (text or "").strip()
    if not t:
        return False
    known = (
        list(OFF_TOPIC)
        + list(INJECTION)
        + [
            MEDICAL_BOUNDARY,
            PHASE_CORRECTION_WITHOUT,
            CRISIS_EGYPT,
            CRISIS_UNKNOWN,
            MILD_DISTRESS_EGYPT,
            MILD_DISTRESS_UNKNOWN,
            brand_recommendation_fallback(language="ar"),
            brand_recommendation_fallback(language="en"),
            safety_assurance_fallback(language="ar"),
            safety_assurance_fallback(language="en"),
        ]
        + list(SAFE_FALLBACK)
    )
    if t in known:
        return True
    # PHASE_CORRECTION_WITH has a placeholder — match by prefix/suffix.
    if t.startswith("اللي عندي في بياناتك إن مرحلتك دلوقتي ") and (
        "شاشة الدورة" in t
    ):
        return True
    return False
