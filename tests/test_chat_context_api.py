"""PROMPT 34A — additive chat context request + greeting on status."""

from __future__ import annotations

import pytest
from sqlmodel import Session

import lib.services.chat_service as chat_service_mod
from lib.services.chat_service import reset_chat_guards_for_tests
from models import ScanHistory, User
from tests.helpers import (
    auth_header,
    create_profile,
    login_user,
    register_user,
    set_tier,
)


@pytest.fixture(autouse=True)
def _reset_guards(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(chat_service_mod, "CHAT_MIN_INTERVAL_SECONDS", 0)
    reset_chat_guards_for_tests()
    yield
    reset_chat_guards_for_tests()


def _user(client, session: Session, email: str, tier: str = "vip") -> tuple[str, User]:
    from sqlmodel import select

    register_user(client, email=email)
    set_tier(session, email=email, tier=tier)
    token = login_user(client, email=email)
    create_profile(client, token)
    user = session.exec(select(User).where(User.email == email)).one()
    return token, user


def _scan(session: Session, user_id: int, name: str = "My Gel") -> ScanHistory:
    scan = ScanHistory(
        user_id=user_id,
        ingredients_text=f"PRODUCT: {name}\nAqua, Fragrance",
        skin_type="oily",
        ingredients_hash=f"h-{name}",
        compatibility_score=0.5,
        safety_score=7,
        skin_type_compatibility=True,
        harmful_ingredients=[
            {"name": "Fragrance", "risk_level": "medium", "reason": "irritant"}
        ],
        medical_verdict="ok",
        product_category="moisturizer",
    )
    session.add(scan)
    session.commit()
    session.refresh(scan)
    return scan


def test_chat_status_greeting_additive(client, session: Session):
    token, user = _user(client, session, "ctx.api.greet@example.com")
    scan = _scan(session, user.user_id or 0, "My Gel")

    r0 = client.get("/api/v1/chat/status", headers=auth_header(token))
    assert r0.status_code == 200
    body0 = r0.json()
    assert body0.get("greeting") in (None, "")
    assert "remaining" in body0

    r1 = client.get(
        f"/api/v1/chat/status?context_type=product_scan&context_id={scan.scan_id}&language=en",
        headers=auth_header(token),
    )
    assert r1.status_code == 200
    body1 = r1.json()
    assert body1["greeting"]
    assert "My Gel" in body1["greeting"]
    assert len(body1["suggested_questions"]) == 3
    assert body1["greeting_context_type"] == "product_scan"


def test_chat_send_accepts_context_object(client, session: Session, monkeypatch):
    token, user = _user(client, session, "ctx.api.send@example.com")
    scan = _scan(session, user.user_id or 0, "Night Cream")

    captured: dict = {}

    def _fake_settled(*_a, **kwargs):
        captured.update(kwargs)
        return "Fragrance can feel harsh on sensitive skin."

    monkeypatch.setattr("main.generate_settled_reply", _fake_settled)

    r = client.post(
        "/api/v1/chat/messages",
        headers=auth_header(token),
        json={
            "message": "Why was fragrance flagged?",
            "language": "en",
            "source": "home",
            "context": {"type": "product_scan", "id": scan.scan_id},
            "client_context": {"window": "night"},
        },
    )
    assert r.status_code == 200, r.text
    assert captured.get("context", {}).get("type") == "product_scan"
    assert captured.get("context", {}).get("id") == scan.scan_id
    assert captured.get("client_context", {}).get("window") == "night"


def test_legacy_source_context_id_still_works(client, session: Session, monkeypatch):
    token, user = _user(client, session, "ctx.api.legacy@example.com")
    scan = _scan(session, user.user_id or 0, "Legacy Gel")

    monkeypatch.setattr(
        "main.generate_settled_reply",
        lambda *a, **k: "Legacy ok.",
    )
    r = client.post(
        "/api/v1/chat/messages",
        headers=auth_header(token),
        json={
            "message": "Tell me about this product",
            "language": "en",
            "source": "product_scan",
            "context_id": scan.scan_id,
        },
    )
    assert r.status_code == 200, r.text
    assert r.json()["reply"] == "Legacy ok."
