"""PROMPT 55E STEP 1b — chat persona validators (fail-first)."""

from __future__ import annotations

from lib.services.chat_persona_guard import (
    arabic_m2_starts_with_hal,
    contains_her_skin_type_label,
    contains_slug_or_snake_token,
    latin_words_outside_allowlist,
)


def test_latin_in_arabic_reply_flags_non_inci():
    # "Flagged" is Latin and not an INCI / app name → violation.
    offenders = latin_words_outside_allowlist(
        "المنتج ده Flagged عندي.",
        allowed={"Parfum", "Ciloria"},
    )
    assert "Flagged" in offenders or "flagged" in {o.lower() for o in offenders}


def test_inci_in_arabic_reply_is_allowed():
    offenders = latin_words_outside_allowlist(
        "فيه Parfum وإنتي قلتيلنا إنه بيضايق بشرتك.",
        allowed={"Parfum", "Ciloria"},
    )
    assert offenders == []


def test_snake_case_slug_is_flagged():
    assert contains_slug_or_snake_token(
        "The moist_fragrance product did not pass."
    )
    assert not contains_slug_or_snake_token(
        "Heads up: this one has Parfum."
    )


def test_arabic_m2_must_not_start_with_hal():
    assert arabic_m2_starts_with_hal("هل حابة نضيفه لروتينك؟")
    assert not arabic_m2_starts_with_hal("تحبي نضيفه لروتينك؟")
    assert not arabic_m2_starts_with_hal("Want me to add it?")


def test_general_sensitive_skin_allowed_her_type_not():
    # General statement about sensitive skin — allowed.
    assert not contains_her_skin_type_label(
        "العطور من أكتر الحاجات اللي بتضايق البشرة الحساسة.",
        her_skin_type="oily",
    )
    # Naming HER type as a reason — not allowed.
    assert contains_her_skin_type_label(
        "المنتج مش مناسب للبشرة الدهنية بتاعتك.",
        her_skin_type="oily",
    )
    assert contains_her_skin_type_label(
        "Not ideal for your oily skin type.",
        her_skin_type="oily",
    )


def test_persona_prompt_contains_style_examples():
    """System prompt for chat must include the 55E bestie examples (no emoji)."""
    import inspect

    import ai_service

    src = inspect.getsource(ai_service.generate_chat_reply)
    assert "تحبي أدورلك" in src or "Heads up: this one has Parfum" in src
    assert "هل حابة" not in src  # bad MSA opener must not be the example
    # No emoji in the style examples block
    assert "🙈" not in src
