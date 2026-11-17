"""PROMPT 55C — anecdote + red-verdict pass-phrase guards."""

from __future__ import annotations

import re

# Drop any sentence that contains these anecdote / personal-experience cues.
_ANECDOTE_EN = (
    "my friend",
    "a friend of mine",
    "i tried",
    "i used",
    "i've used",
)
_ANECDOTE_AR = (
    "صاحبتي",
    "صحبتي",
    "جربته",
    "أنا استخدمت",
)

_PASSED_EN = re.compile(
    r"passed\s+(?:the\s+check|your\s+scan)",
    re.IGNORECASE,
)
_PASSED_AR = re.compile(r"عد[ّ]?ى\s+الفحص")

_RED_TEMPLATE_EN = (
    "This product contains {ingredient}, so it isn't a match for your skin "
    "based on our check. Look for an alternative without it."
)
_RED_TEMPLATE_AR = (
    "المنتج ده فيه {ingredient}، فمش متوافق مع بشرتك حسب فحصنا. "
    "دوّري على بديل من غيره."
)

_SENTENCE_SPLIT = re.compile(r"(?<=[.!?؟…])\s+")


def strip_anecdote_sentences(text: str) -> str:
    """Drop sentences that claim personal anecdotes / friend stories."""
    raw = (text or "").strip()
    if not raw:
        return ""
    kept: list[str] = []
    for sentence in _SENTENCE_SPLIT.split(raw):
        s = sentence.strip()
        if not s:
            continue
        low = s.lower()
        if any(n in low for n in _ANECDOTE_EN):
            continue
        if any(n in s for n in _ANECDOTE_AR):
            continue
        kept.append(s)
    return " ".join(kept).strip()


def enforce_verdict_consistency(
    text: str,
    *,
    verdict_state: str,
    flagged: list[str] | None = None,
    language: str = "en",
) -> str:
    """Replace red+'passed the check' slips with a deterministic flagged template."""
    raw = text or ""
    state = (verdict_state or "").strip().lower()
    if state != "red":
        return raw
    if not (_PASSED_EN.search(raw) or _PASSED_AR.search(raw)):
        return raw
    names = [n.strip() for n in (flagged or []) if n and str(n).strip()]
    ingredient = names[0] if names else (
        "a flagged ingredient" if language != "ar" else "مكوّن عليه ملاحظة"
    )
    if (language or "en").lower().startswith("ar"):
        return _RED_TEMPLATE_AR.format(ingredient=ingredient)
    return _RED_TEMPLATE_EN.format(ingredient=ingredient)


# --- PROMPT 55E stubs (fail-first; replaced by real validators) ---------------


def latin_words_outside_allowlist(
    text: str,
    *,
    allowed: set[str] | None = None,
) -> list[str]:
    """Latin-script tokens in an Arabic reply that are not INCI / app name."""
    _ = (text, allowed)
    return []


def contains_slug_or_snake_token(text: str) -> bool:
    """True when reply leaks a snake_case / slug-like token."""
    _ = text
    return False


def arabic_m2_starts_with_hal(text: str) -> bool:
    """True when an Arabic m2 opens with «هل» (MSA opener)."""
    _ = text
    return False


def contains_her_skin_type_label(
    text: str,
    *,
    her_skin_type: str | None = None,
) -> bool:
    """True when reply names HER skin type as a reason.

    A GENERAL statement about "sensitive skin" / «البشرة الحساسة» is allowed;
    naming her type (oily/dry/…) as hers is not.
    """
    _ = (text, her_skin_type)
    return False
