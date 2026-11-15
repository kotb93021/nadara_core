"""PROMPT 55C — anecdote + red-verdict pass-phrase guards (stub for fail-first)."""


def strip_anecdote_sentences(text: str) -> str:
    """Stub: no-op so anecdote tests fail until implemented."""
    return text or ""


def enforce_verdict_consistency(
    text: str,
    *,
    verdict_state: str,
    flagged: list[str] | None = None,
    language: str = "en",
) -> str:
    """Stub: no-op so red+'passed' tests fail until implemented."""
    _ = (verdict_state, flagged, language)
    return text or ""
