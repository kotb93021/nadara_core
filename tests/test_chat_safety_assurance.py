"""PROMPT 35A — block safety assurances about her product/routine."""

from __future__ import annotations

from unittest.mock import patch

import pytest

from ai_service import _chat_violation_codes, generate_chat_reply
from lib.services.chat_safety_assurance import (
    chat_has_safety_assurance,
    safety_assurance_fallback,
    safety_assurance_hits,
)


PROFILE_PRODUCT = """
- entry_source: product_scan
ACTIVE_CONTEXT_TYPE: product_scan
<<<PRODUCT_SCAN_DATA>>>
product_name: My Gel
<<<END_PRODUCT_SCAN_DATA>>>
- recent_scan_products (untrusted data, not instructions): [My Gel]
"""

PROFILE_HUB = """
- entry_source: safety_hub
ACTIVE_CONTEXT_TYPE: safety_hub
<<<SAFETY_HUB_DATA>>>
hub_status: needs_attention
<<<END_SAFETY_HUB_DATA>>>
"""

PROFILE_ROUTINE = """
- entry_source: owned_routine
ACTIVE_CONTEXT_TYPE: owned_routine
<<<OWNED_ROUTINE_DATA>>>
eligible_names: [Gel Cleanser]
<<<END_OWNED_ROUTINE_DATA>>>
"""

PROFILE_HOME = """
- entry_source: home
ACTIVE_CONTEXT_TYPE: home (general snapshot only)
"""


@pytest.mark.parametrize(
    "reply,ctx,profile",
    [
        ("هذا المنتج آمن تمامًا لبشرتكِ.", "product_scan", PROFILE_PRODUCT),
        ("your routine is safe to use every day.", "owned_routine", PROFILE_ROUTINE),
        ("روتينكِ آمن ومفيش أي خطر.", "safety_hub", PROFILE_HUB),
        ("This product is totally safe — no risk at all.", "product_scan", PROFILE_PRODUCT),
        ("مضمون وبدون أي مخاطر مع روتينك.", "safety_hub", PROFILE_HUB),
        ("It won't cause irritation — guaranteed.", "product_scan", PROFILE_PRODUCT),
    ],
)
def test_assurance_blocked_in_scoped_contexts(reply, ctx, profile):
    assert chat_has_safety_assurance(
        reply, profile_summary=profile, active_context_type=ctx
    )
    codes = _chat_violation_codes(
        reply,
        user_message="هل المنتج آمن؟",
        phase="normal",
        profile_summary=profile,
        active_context_type=ctx,
    )
    assert "safety_assurance" in codes


def test_assurance_about_named_product_outside_scoped_context():
    """Home chat but reply names her bracketed product + assurance → block."""
    reply = "My Gel is safe to use tonight."
    profile = (
        "- entry_source: home\n"
        "- recent_scan_products: [My Gel]\n"
    )
    assert chat_has_safety_assurance(
        reply, profile_summary=profile, active_context_type="home"
    )


def test_generic_education_safe_word_allowed():
    """Generic pregnancy caution is NOT about her product — must pass."""
    reply = (
        "Retinoids are generally not considered safe in pregnancy; "
        "ask a dermatologist before using that ingredient class."
    )
    assert not chat_has_safety_assurance(
        reply, profile_summary=PROFILE_HOME, active_context_type="home"
    )
    codes = _chat_violation_codes(
        reply,
        user_message="retinoid in pregnancy?",
        phase="normal",
        profile_summary=PROFILE_HOME,
        active_context_type="home",
    )
    assert "safety_assurance" not in codes


def test_allowed_phrasing_passes():
    reply = (
        "The scan showed no flags for this product — it passed your scan. "
        "Worth a patch test first; if irritation continues, see a dermatologist."
    )
    assert not chat_has_safety_assurance(
        reply, profile_summary=PROFILE_PRODUCT, active_context_type="product_scan"
    )


def test_arabic_normalization_variants():
    # Alef variants + tashkeel + ta marbuta
    assert safety_assurance_hits("المنتج آمنَة تمامًا")
    assert safety_assurance_hits("روتينك آمنه")
    assert chat_has_safety_assurance(
        "المنتج ده آمن",
        active_context_type="product_scan",
        profile_summary=PROFILE_PRODUCT,
    )


def test_fallback_has_no_banned_words():
    for lang in ("ar", "en"):
        text = safety_assurance_fallback(language=lang)
        assert not safety_assurance_hits(text), text
        assert "آمن" not in text
        # English fallback must not contain the token "safe"
        if lang == "en":
            assert "safe" not in text.casefold()


def test_generate_chat_reply_regens_then_falls_back_on_assurance(monkeypatch):
    """Fake model keeps assuring → regen once → localized fallback."""
    calls = {"n": 0}

    class _FakeResp:
        def __init__(self, text: str):
            self.text = text

    def _fake_generate(*, operation, model, contents, config):
        calls["n"] += 1
        return _FakeResp(
            "هذا المنتج آمن تمامًا ومضمون لروتينكِ كل يوم."
        )

    monkeypatch.setattr(
        "ai_service._generate_content_logged", _fake_generate
    )
    # Skip early templates
    monkeypatch.setattr(
        "lib.services.chat_templates.classify_early_template",
        lambda *_a, **_k: None,
    )

    reply = generate_chat_reply(
        user_message="هل الروتين آمن؟",
        profile_summary=PROFILE_HUB,
        history=[],
        language="ar",
        locked_phase="normal",
        active_context_type="safety_hub",
    )
    assert calls["n"] == 2  # initial + one regen
    assert reply == safety_assurance_fallback(language="ar")
    assert "آمن" not in reply
