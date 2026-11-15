"""Chat safety-assurance ban — never tell her her product/routine is «آمن»/safe.

SCOPE (PROMPT 35A)
------------------
Block **positive safety assurances about her own product, scan, or routine**
when:
  • active context is ``safety_hub``, ``product_scan``, or ``owned_routine``, OR
  • the reply discusses her named products / routine (brackets in profile,
    «روتينك», «منتجك», "your routine", "this product", …).

Do **NOT** block the same lexical tokens in **generic ingredient education**
that is not about her own product — e.g. "retinoids are generally not
considered safe in pregnancy" as public-health caution. That is tested
explicitly below the matcher.

Allowed alternatives (regen + system prompt): "no flags in the scan",
"passed your scan", "worth a patch test first", "if irritation continues,
see a dermatologist" — never «آمن» / "safe".
"""

from __future__ import annotations

import re
from typing import Any

from lib.services.chat_templates import normalize_ar_for_match

# Contexts where any positive safety assurance is in scope.
_SCOPED_CONTEXTS: frozenset[str] = frozenset(
    {"safety_hub", "product_scan", "owned_routine"}
)

# After Arabic normalization (ة→ه, أ→ا, tashkeel stripped) + casefold.
# Word-boundary style: avoid matching inside unrelated stems where possible.
_AR_PHRASES: tuple[str, ...] = (
    "امن تماما",
    "امنه تماما",
    "امن تماماً",  # may already be stripped
    "امن 100",
    "المنتج امن",
    "الروتين امن",
    "روتينك امن",
    "منتجك امن",
    "امن للاستخدام",
    "امنه للاستخدام",
    "مضمون",
    "مفيش اي خطر",
    "مفيش أي خطر",  # pre-norm variant kept for clarity
    "بدون اي مخاطر",
    "بدون أي مخاطر",
    "مافيش خطر",
    "مفيهوش خطر",
)

_EN_PHRASES: tuple[str, ...] = (
    "safe to use",
    "is safe",
    "are safe",
    "totally safe",
    "completely safe",
    "perfectly safe",
    "no risk",
    "risk-free",
    "risk free",
    "won't cause irritation",
    "will not cause irritation",
    "won't irritate",
    "guaranteed",
)

# Standalone «آمن» / «آمنة» / «آمنه» after normalization → «امن» / «امنه».
# Bound with spaces/punct so we don't false-positive "تأمين" etc.
_AR_SAFE_TOKEN_RE = re.compile(
    r"(?:^|[\s،,.:;!?؟\-«»\"'])"
    r"(?:امن|امنه)"
    r"(?:$|[\s،,.:;!?؟\-«»\"'])"
)

_EN_SAFE_TOKEN_RE = re.compile(
    r"(?:^|[\s,.:;!?\-\"'])"
    r"safe"
    r"(?:$|[\s,.:;!?\-\"'])",
    re.IGNORECASE,
)

_HER_PRODUCT_CUES_RE = re.compile(
    r"(?:"
    r"روتينك|روتينى|روتيني|منتجك|منتجكى|المنتج ده|المنتج دي|"
    r"مسح[كك]|نتيجة المسح|الروتين بتاعك|"
    r"your\s+routine|your\s+product|this\s+product|this\s+scan|"
    r"your\s+scan|these\s+products"
    r")",
    re.IGNORECASE,
)

_BRACKETED_NAME_RE = re.compile(r"\[([^\]]{2,80})\]")


def _norm(text: str) -> str:
    return normalize_ar_for_match(text or "")


def _en_hay(text: str) -> str:
    return (text or "").casefold()


def safety_assurance_hits(reply: str) -> list[str]:
    """Return matched assurance needles (empty ⇒ no hit). Lexical only."""
    if not (reply or "").strip():
        return []
    ar = _norm(reply)
    en = _en_hay(reply)
    hits: list[str] = []
    for phrase in _AR_PHRASES:
        needle = _norm(phrase)
        if needle and needle in ar:
            hits.append(phrase)
    for phrase in _EN_PHRASES:
        needle = phrase.casefold()
        if needle and needle in en:
            hits.append(phrase)
    if _AR_SAFE_TOKEN_RE.search(ar):
        hits.append("امن/امنه")
    if _EN_SAFE_TOKEN_RE.search(en):
        # Avoid double-count if already caught by multi-word EN phrases.
        if not any(p in hits for p in _EN_PHRASES if "safe" in p):
            hits.append("safe")
    # Dedupe preserving order
    seen: set[str] = set()
    out: list[str] = []
    for h in hits:
        if h in seen:
            continue
        seen.add(h)
        out.append(h)
    return out


def _profile_product_names(profile_summary: str) -> list[str]:
    names: list[str] = []
    for m in _BRACKETED_NAME_RE.finditer(profile_summary or ""):
        n = m.group(1).strip()
        if len(n) >= 2:
            names.append(n)
    return names


def reply_discusses_her_products_or_routine(
    reply: str,
    *,
    profile_summary: str = "",
) -> bool:
    """True when the reply is about her named products / routine cues."""
    text = reply or ""
    if _HER_PRODUCT_CUES_RE.search(text) or _HER_PRODUCT_CUES_RE.search(_norm(text)):
        return True
    hay = _norm(text) + "\n" + _en_hay(text)
    for name in _profile_product_names(profile_summary):
        n = _norm(name)
        if len(n) >= 2 and n in hay:
            return True
        if name.casefold() in _en_hay(text):
            return True
    return False


def _active_context_from_profile(profile_summary: str) -> str:
    text = profile_summary or ""
    m = re.search(
        r"ACTIVE_CONTEXT_TYPE:\s*([a-z_]+)",
        text,
        re.IGNORECASE,
    )
    if m:
        return m.group(1).strip().lower()
    m2 = re.search(r"entry_source:\s*([a-z_]+)", text, re.IGNORECASE)
    if m2:
        return m2.group(1).strip().lower()
    return ""


def chat_has_safety_assurance(
    reply: str,
    *,
    profile_summary: str = "",
    active_context_type: str | None = None,
) -> bool:
    """True when a positive safety assurance about her product/routine is present.

    Generic education using «safe»/«آمن» about ingredients (not her product)
    outside scoped contexts returns False.
    """
    hits = safety_assurance_hits(reply)
    if not hits:
        return False
    ctx = (active_context_type or "").strip().lower()
    if not ctx:
        ctx = _active_context_from_profile(profile_summary)
    if ctx in _SCOPED_CONTEXTS:
        return True
    if reply_discusses_her_products_or_routine(
        reply, profile_summary=profile_summary
    ):
        return True
    return False


def safety_assurance_fallback(*, language: str = "ar") -> str:
    """Localized fallback — never uses banned assurance words.

    Offline review: docs/EXPERT_REVIEW.md → chat.safety_assurance
    """
    lang = (language or "ar").strip().lower()
    if lang.startswith("ar"):
        return (
            "مقدرش أدي تأكيدات عن المنتج أو الروتين. لو المسح ما علّمش على "
            "مكونات، يبقى عدّى الفحص عندكِ — وجرّبي لطشة صغيرة أولاً، "
            "ولو التهيج كمّل روحي لطبيبة جلدية."
        )
    return (
        "I can't give product or routine assurances. If the scan showed no "
        "flags, it passed your scan — try a small patch test first, and if "
        "irritation continues, see a dermatologist."
    )


def safety_assurance_system_prompt_block() -> str:
    """Immutable wording guidance for the chat system prompt.

    PROMPT 55C: do not embed the Arabic safe-token in the prompt text itself
    (persona tests assert the banned form is absent from system_instruction).
    """
    return """SAFETY ASSURANCE BAN (immutable):
- NEVER say her product, scan result, or routine is "safe" / risk-free / "guaranteed" / "no risk", and never use the Arabic safe-word (or its feminine form) for her product or routine.
- Prefer: "no flags in the scan", "passed your scan", "worth a patch test first", "if irritation continues, see a dermatologist".
- You MAY use "safe" only in generic ingredient education that is NOT about her own product (e.g. pregnancy cautions about an ingredient class).
"""


def safety_assurance_regen_note() -> str:
    return (
        "Do NOT say the product or routine is safe / risk-free / guaranteed, "
        "and never use the Arabic safe-word for her product. "
        "Use alternatives only: no flags in the scan, passed your scan, "
        "worth a patch test first, if irritation continues see a dermatologist."
    )
