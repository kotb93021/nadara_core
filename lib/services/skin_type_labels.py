"""PROMPT 55B — never label her skin in report text.

``neutralize_skin_type_labels`` rewrites skin-type labels (oily / dry /
combination / normal / sensitive skin, EN + AR) in PROSE into "your skin" /
«بشرتك» phrasing, so the report never tells her what "type" she is and a
mismatch reads "isn't a match for your skin".

DO NOT call it on product names, brands, display names or ingredient names:
a product can legitimately be called "... for Oily Skin" and that title must
stay exactly as printed on the pack. Use ``neutralize_report_fields`` — it only
touches report text fields (personal_note, medical_verdict, natural_tip and the
reason of each flagged ingredient) and leaves identity fields alone.
"""

from __future__ import annotations

import re
from typing import Any

# --- English ------------------------------------------------------------------
_EN_LABEL = r"(?:oily|dry|combination|combo|normal|sensitive)"
# "oily", "oily/dry", "oily and combination", "dry, oily or normal"
_EN_LABELS = rf"{_EN_LABEL}(?:\s*(?:/|,|&|and|or)\s*{_EN_LABEL})*"
# "oily skin", "oily skin type(s)", "oily-skin" (not "oily skinned").
_EN_SKIN = rf"(?:{_EN_LABELS})[\s-]+skin(?:[\s-]+types?)?\b"
_EN_ART = r"(?:(?:an?|the|your|her)\s+)?"

_EN_POSITIVE_ADJ = (
    r"(?:suitable|suited|well[- ]suited|ideal|good|great|right|appropriate|"
    r"perfect|fine|okay|ok|designed|formulated|made|meant|best|recommended)"
)
_EN_NEGATIVE_ADJ = (
    r"(?:not\s+(?:suitable|suited|ideal|good|right|appropriate|recommended)|"
    r"unsuitable|unsuited|inappropriate|too\s+(?:heavy|harsh|rich|strong|drying))"
)

_EN_VERB_PREFIX = {
    "looks": "looks like a match",
    "look": "look like a match",
    "seems": "seems like a match",
    "seem": "seem like a match",
    "appears": "appears to be a match",
    "appear": "appear to be a match",
    "is": "is a match",
    "are": "are a match",
    "be": "be a match",
    "may be": "may be a match",
    "might be": "might be a match",
    "could be": "could be a match",
}
_EN_VERBS = "|".join(
    sorted((re.escape(v) for v in _EN_VERB_PREFIX), key=len, reverse=True)
)

# "(is|looks) not suitable for oily skin" -> "isn't a match for your skin"
_EN_NEG_RE = re.compile(
    rf"\b(?:(?:{_EN_VERBS})\s+)?{_EN_NEGATIVE_ADJ}\s+for\s+{_EN_ART}{_EN_SKIN}",
    re.IGNORECASE,
)
_EN_POS_RE = re.compile(
    rf"\b(?P<verb>{_EN_VERBS})\s+{_EN_POSITIVE_ADJ}\s+for\s+{_EN_ART}{_EN_SKIN}",
    re.IGNORECASE,
)
_EN_POS_BARE_RE = re.compile(
    rf"\b{_EN_POSITIVE_ADJ}\s+for\s+{_EN_ART}{_EN_SKIN}",
    re.IGNORECASE,
)
_EN_PEOPLE_RE = re.compile(
    rf"\b(?P<prep>for|on|to)\s+(?:people|those|anyone|users|women|someone|"
    rf"folks|everyone)\s+with\s+{_EN_SKIN}",
    re.IGNORECASE,
)
_EN_PREP_RE = re.compile(
    rf"\b(?P<prep>for|on|to|with|of|in)\s+{_EN_ART}{_EN_SKIN}",
    re.IGNORECASE,
)
_EN_BARE_RE = re.compile(rf"\b{_EN_ART}{_EN_SKIN}", re.IGNORECASE)

# --- Arabic -------------------------------------------------------------------
_AR_LABEL = (
    r"(?:دهنية|دهني|جافة|جاف|مختلطة|مختلط|مركبة|مركب|عادية|عادي|حساسة|حساس)"
)
_AR_LABELS = (
    rf"(?:ال)?{_AR_LABEL}"
    rf"(?:\s*(?:/|،|,)?\s*(?:و|أو|او)?\s*(?:ال)?{_AR_LABEL})*"
)
# Optional clitic before "بشرة": و/ف + (لل | ل | بال | ب | ال)
_AR_SKIN_RE = re.compile(
    rf"(?<![\u0600-\u06FF])(?P<cl>[وف]?)(?P<pre>لل|ل|بال|ب|ال)?"
    rf"بشر(?:ة|ت[كي])[\u064B-\u0652]*\s+{_AR_LABELS}(?![\u0600-\u06FF])"
)
_AR_PRE_MAP = {"لل": "ل", "ل": "ل", "بال": "ب", "ب": "ب", "ال": ""}

_SENTENCE_START = re.compile(r"(?:^|[.!?؟\n])\s*$")


def _cap(phrase: str, text: str, start: int) -> str:
    if _SENTENCE_START.search(text[:start]):
        return phrase[:1].upper() + phrase[1:]
    return phrase


def _neutralize_en(text: str) -> str:
    def neg(m: re.Match[str]) -> str:
        return _cap("isn't a match for your skin", m.string, m.start())

    def pos(m: re.Match[str]) -> str:
        verb = m.group("verb").strip().lower()
        phrase = f"{_EN_VERB_PREFIX.get(verb, 'is a match')} for your skin"
        return _cap(phrase, m.string, m.start())

    def pos_bare(m: re.Match[str]) -> str:
        return _cap("a match for your skin", m.string, m.start())

    def prep(m: re.Match[str]) -> str:
        return f"{m.group('prep').lower()} your skin"

    def bare(m: re.Match[str]) -> str:
        return _cap("your skin", m.string, m.start())

    text = _EN_NEG_RE.sub(neg, text)
    text = _EN_POS_RE.sub(pos, text)
    text = _EN_POS_BARE_RE.sub(pos_bare, text)
    text = _EN_PEOPLE_RE.sub(prep, text)
    text = _EN_PREP_RE.sub(prep, text)
    text = _EN_BARE_RE.sub(bare, text)
    return text


def _neutralize_ar(text: str) -> str:
    def repl(m: re.Match[str]) -> str:
        cl = m.group("cl") or ""
        pre = _AR_PRE_MAP.get(m.group("pre") or "", "")
        return f"{cl}{pre}بشرتك"

    return _AR_SKIN_RE.sub(repl, text)


def neutralize_skin_type_labels(text: str, lang: str = "en") -> str:
    """Replace skin-type labels in prose with "your skin" / «بشرتك» wording.

    Report text only — never call this on product names or brands.
    """
    if not isinstance(text, str):
        return ""
    if not text:
        return text
    arabic = (lang or "en").strip().lower().startswith("ar")
    out = text
    # Primary language first, then the other one (mixed text is harmless).
    if arabic:
        out = _neutralize_ar(out)
        out = _neutralize_en(out)
    else:
        out = _neutralize_en(out)
        out = _neutralize_ar(out)
    return out


def contains_skin_type_label(text: str) -> bool:
    """True when prose still carries a skin-type label (EN or AR)."""
    if not text:
        return False
    return bool(_EN_BARE_RE.search(text) or _AR_SKIN_RE.search(text))


# Report text fields (top level) and per-flag text keys that are prose.
REPORT_TEXT_FIELDS: tuple[str, ...] = ("personal_note", "medical_verdict", "natural_tip")
FLAG_TEXT_KEYS: tuple[str, ...] = ("reason", "why")


def neutralize_report_fields(
    payload: dict[str, Any], lang: str = "en"
) -> dict[str, Any]:
    """Return a copy with skin-type labels neutralized in report prose only.

    Untouched on purpose: product_name, brand, display_name, detected_*,
    product_label and ingredient names (``harmful_ingredients[].name``).
    """
    out = dict(payload or {})
    for key in REPORT_TEXT_FIELDS:
        value = out.get(key)
        if isinstance(value, str) and value:
            out[key] = neutralize_skin_type_labels(value, lang)
    flags = out.get("harmful_ingredients")
    if isinstance(flags, list):
        out["harmful_ingredients"] = [
            neutralize_flag_text(flag, lang) for flag in flags
        ]
    return out


def neutralize_flag_text(flag: Any, lang: str = "en") -> Any:
    """Neutralize only the prose of one flag (``reason`` / ``why``)."""
    if not isinstance(flag, dict):
        return flag
    new_flag = dict(flag)
    for key in FLAG_TEXT_KEYS:
        value = new_flag.get(key)
        if isinstance(value, str) and value:
            new_flag[key] = neutralize_skin_type_labels(value, lang)
    return new_flag
