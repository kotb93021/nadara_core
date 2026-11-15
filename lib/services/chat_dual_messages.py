"""PROMPT 55C — parse {"m1","m2"} chat JSON (stub for fail-first)."""


def parse_dual_messages(raw: str) -> tuple[str, str, str]:
    """Return (m1, m2, reply). Stub: no JSON parse — whole string as m1."""
    text = (raw or "").strip()
    return text, "", text
