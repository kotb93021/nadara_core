"""Validate GEMINI_API_KEY before live eval / real Gemini calls (PROMPT 50D)."""

from __future__ import annotations

import os

_PLACEHOLDERS = frozenset(
    {
        "",
        "x",
        "test",
        "dummy",
        "fake",
        "none",
        "null",
        "your_key_here",
        "changeme",
        "test-dummy-key-not-real",
    }
)


def gemini_key_is_usable(key: str | None = None) -> bool:
    raw = (key if key is not None else os.environ.get("GEMINI_API_KEY")) or ""
    value = raw.strip().strip('"').strip("'")
    if len(value) < 20:
        return False
    if value.lower() in _PLACEHOLDERS:
        return False
    # pytest harness often injects short or dummy keys.
    if "PYTEST_CURRENT_TEST" in os.environ and value.lower().startswith("test"):
        return False
    return True


def require_usable_gemini_key(key: str | None = None) -> str:
    raw = (key if key is not None else os.environ.get("GEMINI_API_KEY")) or ""
    value = raw.strip().strip('"').strip("'")
    if not gemini_key_is_usable(value):
        raise SystemExit(
            "GEMINI_API_KEY missing, too short (<20), or looks like a placeholder "
            "(e.g. x/test). Refusing to run live eval."
        )
    return value
