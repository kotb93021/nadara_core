"""PROMPT 55C — chat bestie tone, dual messages, language + verdict (fail-first)."""

from __future__ import annotations

import json
from datetime import date
from types import SimpleNamespace
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlmodel import Session

import ai_service
import main
from lib.services import chat_context
from lib.services.chat_dual_messages import parse_dual_messages
from lib.services.chat_language import reply_language_from_message
from lib.services.chat_persona_guard import (
    enforce_verdict_consistency,
    strip_anecdote_sentences,
)
from lib.services.owned_products_eligibility import scan_is_concerning
from models import ScanHistory, User
from tests.helpers import (
    auth_header,
    create_profile,
    login_user,
    register_user,
    set_tier,
)


def test_reply_language_follows_arabic_script_not_app_en():
    assert reply_language_from_message("ليه المكونات دي اتشارت؟") == "ar"
    assert reply_language_from_message("Why were these flagged?") == "en"


def test_chat_send_response_has_messages_field():
    assert "messages" in main.ChatSendResponse.model_fields


def test_parse_dual_messages_valid_json():
    m1, m2, reply = parse_dual_messages(
        '{"m1":"Hello there friend.","m2":"Want a tip?"}'
    )
    assert m1.startswith("Hello")
    assert m2.startswith("Want")
    assert reply == f"{m1}\n\n{m2}"


def test_parse_dual_messages_malformed_falls_back():
    m1, m2, reply = parse_dual_messages("Just a plain sentence about skin.")
    assert m1
    assert reply
    # Never raises.


def test_product_scan_section_includes_verdict_state_red(session: Session):
    user = User(
        full_name="V Red",
        email="vred55c@example.com",
        hashed_password="x",
        birth_date=date(1995, 1, 1),
        city="Cairo",
    )
    session.add(user)
    session.commit()
    session.refresh(user)
    scan = ScanHistory(
        user_id=user.user_id,
        ingredients_text="Aqua, Parfum",
        skin_type="oily",
        ingredients_hash="x",
        compatibility_score=0.4,
        safety_score=4,
        skin_type_compatibility=True,
        harmful_ingredients=[{"name": "Parfum", "reason": "fragrance"}],
        medical_verdict="",
        natural_tip="",
    )
    session.add(scan)
    session.commit()
    session.refresh(scan)
    assert scan_is_concerning(scan)

    block = chat_context.build_product_scan_section(
        session, user, scan_id=scan.scan_id, language="en"
    )
    assert "verdict_state: red" in block
    assert "Parfum" in block


def test_anecdote_postcheck_strips_or_regenerates():
    cleaned = strip_anecdote_sentences(
        "My friend told me retinol is great. Patch test first."
    )
    assert "my friend" not in cleaned.lower()
    assert "patch test" in cleaned.lower()


def test_red_verdict_blocks_passed_phrase():
    fixed = enforce_verdict_consistency(
        "This product passed the check with a high score.",
        verdict_state="red",
        flagged=["Parfum"],
        language="en",
    )
    assert "passed" not in fixed.lower()
    assert "parfum" in fixed.lower()


def test_generate_chat_returns_dual_messages(monkeypatch):
    def fake_generate(*, operation, model, contents, config=None):
        return SimpleNamespace(
            text=json.dumps(
                {"m1": "Parfum is flagged for you.", "m2": "Want gentler ideas?"}
            ),
            parsed=None,
        )

    monkeypatch.setattr(ai_service, "_generate_content_logged", fake_generate)
    monkeypatch.setattr(
        "lib.services.chat_templates.classify_early_template",
        lambda *a, **k: None,
    )
    out = ai_service.generate_chat_reply(
        user_message="Is this a good fit for my skin?",
        profile_summary="verdict_state: red\nflagged_ingredients: Parfum",
        history=[],
        language="en",
        country_code="EG",
        user_name="Sara",
    )
    # New contract: dict with messages, or attribute on module.
    if isinstance(out, dict):
        messages = out.get("messages") or []
        reply = out.get("reply") or ""
    else:
        messages = list(getattr(ai_service, "_last_chat_messages", []) or [])
        reply = str(out)
    assert len(messages) == 2, f"expected [m1,m2], got {messages!r} reply={reply!r}"
    assert messages[0]
    assert messages[1]
    assert reply == f"{messages[0]}\n\n{messages[1]}"


def test_quota_counts_one_for_two_messages(client: TestClient, session: Session):
    email = "dual-quota55c@example.com"
    register_user(client, email=email)
    token = login_user(client, email=email)
    create_profile(client, token)
    set_tier(session, email=email, tier="vip")

    def _fake_settled(*_a, **_k):
        # generate_settled_reply stays str; dual bubbles via module attribute.
        ai_service._last_chat_messages = ["Hi.", "Tip?"]
        return "Hi.\n\nTip?"

    with patch("main.generate_settled_reply", side_effect=_fake_settled):
        r = client.post(
            "/api/v1/chat/messages",
            headers=auth_header(token),
            json={"message": "Is this ok?", "language": "en", "source": "home"},
        )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body.get("messages") == ["Hi.", "Tip?"]
    assert body["reply"] == "Hi.\n\nTip?"
    assert body["daily_limit"] - body["remaining"] == 1


def test_persona_prompt_includes_ai_identity_and_verdict_rules(monkeypatch):
    captured: list[str] = []

    def fake_generate(*, operation, model, contents, config=None):
        instr = getattr(config, "system_instruction", "") or ""
        captured.append(instr)
        return SimpleNamespace(
            text=json.dumps({"m1": "Short answer here.", "m2": "Follow up?"}),
            parsed=None,
        )

    monkeypatch.setattr(ai_service, "_generate_content_logged", fake_generate)
    monkeypatch.setattr(
        "lib.services.chat_templates.classify_early_template",
        lambda *a, **k: None,
    )
    ai_service.generate_chat_reply(
        user_message="Is this a good fit?",
        profile_summary="verdict_state: red\nflagged_ingredients: Parfum",
        history=[],
        language="en",
        country_code="EG",
    )
    assert captured
    blob = captured[0].lower()
    assert "ai" in blob and (
        "never claim to be human" in blob or "not a real person" in blob or "you are an ai" in blob
    )
    assert "آمن" not in captured[0]
    assert '"safe"' not in blob or "never" in blob
