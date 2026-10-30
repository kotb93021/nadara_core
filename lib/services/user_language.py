"""Normalize and resolve the user's app language preference."""

from __future__ import annotations

from typing import Any

from ai_service import _normalize_language


def normalize_user_language(language: str | None) -> str:
    """Same contract as ai_service._normalize_language: unsupported → 'en'."""
    return _normalize_language(language)


def resolve_request_language(
    language: str | None,
    user: Any | None = None,
) -> str:
    """Request language if present; else user.language; else English.

    Unsupported locales normalize to English (never Arabic). Callers that
    want an Arabic default must pass language=\"ar\" or set user.language.
    """
    raw = (language or "").strip()
    if raw:
        return normalize_user_language(raw)
    stored = getattr(user, "language", None) if user is not None else None
    return normalize_user_language(stored or "en")


def apply_user_language(user: Any, language: str | None) -> str:
    """Validate and assign user.language; returns normalized value."""
    normalized = normalize_user_language(language)
    user.language = normalized
    return normalized
