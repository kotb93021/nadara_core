"""PROMPT 55C/55E — anecdote, verdict, and chat-tone guards."""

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

# Latin-script "words" (letters + optional internal hyphen/apostrophe).
_LATIN_WORD = re.compile(r"[A-Za-z][A-Za-z0-9'\-]*")
# snake_case or slug-like tokens (moist_fragrance, vitamin-c-serum with underscore).
_SNAKE_OR_SLUG = re.compile(r"\b[a-z][a-z0-9]*(?:_[a-z0-9]+)+\b", re.IGNORECASE)
_AR_M2_HAL = re.compile(r"^\s*هل\b")

# Map profile skin-type codes → phrases that name HER type (not general sensitive).
_HER_TYPE_EN: dict[str, tuple[str, ...]] = {
    "oily": ("your oily skin", "oily skin type", "for oily skin"),
    "dry": ("your dry skin", "dry skin type", "for dry skin"),
    "combination": (
        "your combination skin",
        "combination skin type",
        "for combination skin",
    ),
    "combo": (
        "your combination skin",
        "combination skin type",
        "for combination skin",
    ),
    "normal": ("your normal skin", "normal skin type", "for normal skin"),
    "sensitive": (
        "your sensitive skin",
        "sensitive skin type",
        "for your sensitive",
    ),
}
_HER_TYPE_AR: dict[str, tuple[str, ...]] = {
    "oily": (
        "بشرتك الدهنية",
        "البشرة الدهنية بتاعتك",
        "للبشرة الدهنية بتاعتك",
        "للدهنية بتاعتك",
    ),
    "dry": (
        "بشرتك الجافة",
        "البشرة الجافة بتاعتك",
        "للبشرة الجافة بتاعتك",
        "للجافة بتاعتك",
    ),
    "combination": (
        "بشرتك المختلطة",
        "البشرة المختلطة بتاعتك",
        "للبشرة المختلطة بتاعتك",
        "للمختلطة بتاعتك",
    ),
    "combo": (
        "بشرتك المختلطة",
        "البشرة المختلطة بتاعتك",
        "للبشرة المختلطة بتاعتك",
        "للمختلطة بتاعتك",
    ),
    "normal": (
        "بشرتك العادية",
        "البشرة العادية بتاعتك",
        "للبشرة العادية بتاعتك",
    ),
    "sensitive": (
        "بشرتك الحساسة",
        "البشرة الحساسة بتاعتك",
        "للبشرة الحساسة بتاعتك",
        "للحساسة بتاعتك",
    ),
}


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


def latin_words_outside_allowlist(
    text: str,
    *,
    allowed: set[str] | None = None,
) -> list[str]:
    """Latin-script tokens in text that are not on the INCI / app allowlist.

    Used for Arabic replies: Latin is only OK for INCI names present in the
    scan/profile context and the app name (e.g. Ciloria).
    """
    allow = {(a or "").strip() for a in (allowed or set()) if (a or "").strip()}
    allow_cf = {a.casefold() for a in allow}
    offenders: list[str] = []
    for match in _LATIN_WORD.finditer(text or ""):
        token = match.group(0)
        if token.casefold() in allow_cf:
            continue
        offenders.append(token)
    return offenders


def contains_slug_or_snake_token(text: str) -> bool:
    """True when reply leaks a snake_case / slug-like token."""
    return bool(_SNAKE_OR_SLUG.search(text or ""))


def arabic_m2_starts_with_hal(text: str) -> bool:
    """True when an Arabic m2 opens with «هل» (MSA opener)."""
    raw = (text or "").strip()
    if not raw:
        return False
    # Only meaningful for Arabic-script openings.
    if not any("\u0600" <= ch <= "\u06FF" for ch in raw[:8]):
        return False
    return bool(_AR_M2_HAL.match(raw))


def contains_her_skin_type_label(
    text: str,
    *,
    her_skin_type: str | None = None,
) -> bool:
    """True when reply names HER skin type as a reason.

    A GENERAL statement about "sensitive skin" / «البشرة الحساسة» is allowed
    (codified AR1 exception). Naming her type (oily/dry/…) as hers is not.
    """
    raw = text or ""
    if not raw:
        return False
    code = (her_skin_type or "").strip().lower()
    low = raw.lower()
    if not code:
        # Without a known type, only catch clear possessives — not general
        # «البشرة الحساسة» / abstract sensitive-skin wording.
        for phrases in _HER_TYPE_EN.values():
            if any(p in low for p in phrases if p.startswith("your ")):
                return True
        for phrases in _HER_TYPE_AR.values():
            if any(p in raw for p in phrases if "بتاعتك" in p):
                return True
        return False

    for phrase in _HER_TYPE_EN.get(code, ()):
        if phrase in low:
            return True
    for phrase in _HER_TYPE_AR.get(code, ()):
        if phrase in raw:
            return True
    return False


def allowlist_from_profile_summary(profile_summary: str = "") -> set[str]:
    """INCI / app names callers may leave in Latin inside an Arabic reply."""
    allowed = {"Ciloria", "ciloria"}
    state_flagged: list[str] = []
    for line in (profile_summary or "").splitlines():
        stripped = line.strip()
        low = stripped.lower()
        if low.startswith("flagged_ingredients:"):
            rest = stripped.split(":", 1)[1].strip()
            if rest and rest not in {"(none)", "-"}:
                state_flagged.extend(
                    part.strip() for part in rest.split(",") if part.strip()
                )
        elif stripped.startswith("- ") or stripped.startswith("  - "):
            item = stripped.lstrip("- ").strip()
            if item and item != "(none)":
                name = item.split("(", 1)[0].split(":", 1)[0].strip()
                if name:
                    state_flagged.append(name)
        elif low.startswith("ingredient") or "inci" in low:
            # Free-form INCI lines — grab Latin tokens as candidates.
            for match in _LATIN_WORD.finditer(stripped):
                state_flagged.append(match.group(0))
    for name in state_flagged:
        if name:
            allowed.add(name)
    return allowed


__all__ = [
    "allowlist_from_profile_summary",
    "arabic_m2_starts_with_hal",
    "contains_her_skin_type_label",
    "contains_slug_or_snake_token",
    "enforce_verdict_consistency",
    "latin_words_outside_allowlist",
    "strip_anecdote_sentences",
]
