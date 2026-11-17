"""PROMPT 55D STEP 3 — chat dual-message robustness (fail-first).

Malformed / partial model outputs must always degrade to a valid reply +
messages (1 or 2 bubbles), never empty bubbles, never 500. One quota use.
"""

from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

import ai_service
import lib.services.chat_service as chat_service_mod
from lib.services.chat_dual_messages import parse_dual_messages
from lib.services.chat_service import reset_chat_guards_for_tests
from tests.helpers import (
    auth_header,
    create_profile,
    login_user,
    register_user,
    set_tier,
)


@pytest.fixture(autouse=True)
def _reset_guards(monkeypatch: pytest.MonkeyPatch):
    # Allow rapid sequential sends in full suite; production default remains 2s.
    monkeypatch.setattr(chat_service_mod, "CHAT_MIN_INTERVAL_SECONDS", 0)
    reset_chat_guards_for_tests()
    yield
    reset_chat_guards_for_tests()


def test_parse_non_json_text():
    m1, m2, reply = parse_dual_messages("Just a plain helpful tip about glycerin.")
    assert m1
    assert reply
    assert m1.strip() != ""
    # Single bubble OK
    assert reply == m1 or "\n\n" in reply


def test_parse_json_only_m1():
    m1, m2, reply = parse_dual_messages(json.dumps({"m1": "Only one part here."}))
    assert m1 == "Only one part here."
    assert m2 == ""
    assert reply == m1
    assert reply.strip() != ""


def test_parse_empty_m2():
    m1, m2, reply = parse_dual_messages(
        json.dumps({"m1": "Hello there friend.", "m2": "   "})
    )
    assert m1.startswith("Hello")
    assert m2 == ""
    assert reply == m1


def test_parse_code_fenced_json():
    raw = '```json\n{"m1":"Fenced one.","m2":"Fenced two."}\n```'
    m1, m2, reply = parse_dual_messages(raw)
    assert m1 == "Fenced one."
    assert m2 == "Fenced two."
    assert reply == "Fenced one.\n\nFenced two."


def test_parse_very_long_parts_truncated():
    long_m1 = ("word " * 200).strip()
    long_m2 = ("tip " * 200).strip()
    m1, m2, reply = parse_dual_messages(
        json.dumps({"m1": long_m1, "m2": long_m2})
    )
    # Sensible truncation — neither part empty; combined stays bounded.
    assert m1 and m2
    assert len(m1) <= 600
    assert len(m2) <= 600
    assert reply.strip() != ""


def test_generate_chat_non_json_never_empty(monkeypatch):
    monkeypatch.setattr(
        "lib.services.chat_templates.classify_early_template",
        lambda *a, **k: None,
    )

    def fake_generate(*, operation, model, contents, config=None):
        return SimpleNamespace(text="Plain prose about niacinamide.", parsed=None)

    monkeypatch.setattr(ai_service, "_generate_content_logged", fake_generate)
    out = ai_service.generate_chat_reply(
        user_message="Tell me about niacinamide",
        profile_summary="verdict_state: green",
        history=[],
        language="en",
        country_code="EG",
    )
    assert isinstance(out, str) and out.strip()
    msgs = list(getattr(ai_service, "_last_chat_messages", []) or [])
    assert len(msgs) >= 1
    assert all(m.strip() for m in msgs)


def test_generate_chat_code_fence_yields_two(monkeypatch):
    monkeypatch.setattr(
        "lib.services.chat_templates.classify_early_template",
        lambda *a, **k: None,
    )

    def fake_generate(*, operation, model, contents, config=None):
        return SimpleNamespace(
            text='```json\n{"m1":"First bubble.","m2":"Second bubble."}\n```',
            parsed=None,
        )

    monkeypatch.setattr(ai_service, "_generate_content_logged", fake_generate)
    out = ai_service.generate_chat_reply(
        user_message="Hi",
        profile_summary="verdict_state: green",
        history=[],
        language="en",
    )
    assert out.strip()
    msgs = list(getattr(ai_service, "_last_chat_messages", []) or [])
    assert msgs == ["First bubble.", "Second bubble."]


def test_http_malformed_still_200_with_messages(client, session, monkeypatch):
    email = "robust-chat@example.com"
    register_user(client, email=email)
    tok = login_user(client, email=email)
    create_profile(client, tok)
    set_tier(session, email=email, tier="vip")

    monkeypatch.setattr(
        "lib.services.chat_templates.classify_early_template",
        lambda *a, **k: None,
    )

    def fake_generate(*, operation, model, contents, config=None):
        return SimpleNamespace(text="Not json at all, just text.", parsed=None)

    monkeypatch.setattr(ai_service, "_generate_content_logged", fake_generate)

    r = client.post(
        "/api/v1/chat/messages",
        headers=auth_header(tok),
        json={"message": "Hello?", "language": "en", "source": "home"},
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["reply"].strip()
    assert isinstance(body.get("messages"), list)
    assert len(body["messages"]) >= 1
    assert all(str(m).strip() for m in body["messages"])
    # One quota use
    assert body["daily_limit"] - body["remaining"] == 1
