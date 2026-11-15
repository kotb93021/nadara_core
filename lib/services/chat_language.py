"""PROMPT 55C — reply language from the user's last message script."""

from __future__ import annotations


def reply_language_from_message(text: str) -> str:
    """Return 'ar' if any Arabic-script char is present, else 'en'."""
    for ch in text or "":
        if "\u0600" <= ch <= "\u06FF":
            return "ar"
    return "en"
