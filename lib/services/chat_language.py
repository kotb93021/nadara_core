"""PROMPT 55C — reply language from the user's last message script.

Stub until 55C implementation: always returns app-style English so fail-first
tests that expect Arabic-script detection assert red.
"""


def reply_language_from_message(text: str) -> str:
    """Return 'ar' or 'en' from the message script. Stub: always 'en'."""
    _ = text
    return "en"
