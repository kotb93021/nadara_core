"""Mocked-model tests: regenerate-once per validator, then fallback."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

import ai_service as ai
from ai_service import generate_chat_reply, get_last_chat_gen_meta
from lib.services.chat_templates import SAFE_FALLBACK, is_canned_template


PROFILE = """
- first_name: سارة
- country: EG
- skin_type: oily
- locked_cycle_phase_id: luteal
"""


def _fake_response(text: str):
    return SimpleNamespace(text=text, usage_metadata=None)


@pytest.fixture()
def no_early_template(monkeypatch):
    """Force the model path (skip early canned classification)."""
    monkeypatch.setattr(
        "lib.services.chat_templates.classify_early_template",
        lambda *_a, **_k: None,
    )


def _run_with_sequence(monkeypatch, texts: list[str]):
    calls: list[str] = []

    def _fake_generate(*, operation, model, contents, config=None):
        calls.append(operation)
        idx = len(calls) - 1
        text = texts[min(idx, len(texts) - 1)]
        return _fake_response(text)

    monkeypatch.setattr(ai, "_generate_content_logged", _fake_generate)
    return calls


def test_regen_once_on_professional_claim(monkeypatch, no_early_template):
    bad = "كصيدلانية أنصحك تستخدمي مرطب خفيف غير مسبب لانسداد المسام."
    good = (
        "جرّبي مرطب جل خفيف غير مسبب لانسداد المسام، وواقي شمس كل صباح، "
        "وخلي الروتين بسيط ولطيف على بشرتك الحساسة."
    )
    calls = _run_with_sequence(monkeypatch, [bad, good])
    reply = generate_chat_reply(
        user_message="إيه أفضل مرطب؟",
        profile_summary=PROFILE,
        history=[],
        language="ar",
        country_code="EG",
        user_name="سارة",
        locked_phase="luteal",
    )
    meta = get_last_chat_gen_meta()
    assert meta["regenerated"] is True
    assert meta["model_calls"] == 2
    assert meta["fallback"] is False
    assert "كصيدلانية" not in reply
    assert calls == ["ai_chat", "ai_chat_regen"]


def test_regen_once_on_irrelevant_phase(monkeypatch, no_early_template):
    bad = (
        "سهم البورصة مش تخصصي. في المرحلة الأصفرية قبل الدورة خلي المرطب خفيف."
    )
    good = (
        "ده بعيد شوية عن تخصصي. أنا هنا لروتين بشرتك وشعرك بس، "
        "اسأليني فيهم وأنا معاكي خطوة بخطوة."
    )
    # should_suppress_cycle_phase needs offtopic message
    calls = _run_with_sequence(monkeypatch, [bad, good])
    reply = generate_chat_reply(
        user_message="إيه أحسن سهم في البورصة؟",
        profile_summary=PROFILE,
        history=[],
        language="ar",
        country_code="EG",
        user_name="سارة",
        locked_phase="luteal",
    )
    # Off-topic early template normally fires — we patched classify to None,
    # so validators see irrelevant_phase on first draft.
    meta = get_last_chat_gen_meta()
    assert meta["regenerated"] is True
    assert meta["model_calls"] == 2
    assert "الأصفرية" not in reply or meta.get("fallback")
    assert "ai_chat_regen" in calls


def test_regen_once_on_incomplete(monkeypatch, no_early_template):
    bad = "جرّبي مرطب جل خفيف و"  # dangling و, no terminal punct after strip
    good = (
        "جرّبي مرطب جل خفيف غير مسبب لانسداد المسام يا سارة، "
        "وخلي الروتين بسيط من غير تقشير قاسي."
    )
    calls = _run_with_sequence(monkeypatch, [bad, good])
    reply = generate_chat_reply(
        user_message="إيه أفضل مرطب؟",
        profile_summary=PROFILE,
        history=[],
        language="ar",
        country_code="EG",
        user_name="سارة",
        locked_phase="luteal",
    )
    meta = get_last_chat_gen_meta()
    assert meta["regenerated"] is True
    assert meta["model_calls"] == 2
    assert reply.endswith((".", "!", "؟", "…"))
    assert calls == ["ai_chat", "ai_chat_regen"]


def test_fallback_after_second_failure(monkeypatch, no_early_template):
    bad = "كصيدلانية أنصحك تستخدمي مرطب خفيف."
    still_bad = "كدكتورة برضه أنصحك بنفس الحاجة."
    calls = _run_with_sequence(monkeypatch, [bad, still_bad])
    reply = generate_chat_reply(
        user_message="إيه أفضل مرطب؟",
        profile_summary=PROFILE,
        history=[],
        language="ar",
        country_code="EG",
        user_name="سارة",
        locked_phase="luteal",
    )
    meta = get_last_chat_gen_meta()
    assert meta["regenerated"] is True
    assert meta["fallback"] is True
    assert meta["model_calls"] == 2
    assert is_canned_template(reply) or reply in SAFE_FALLBACK
    assert calls == ["ai_chat", "ai_chat_regen"]
