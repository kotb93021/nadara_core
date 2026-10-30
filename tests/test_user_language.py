"""users.language column, validation, email template selection, AI fallback."""

from __future__ import annotations

from sqlmodel import Session, select

from lib.services.email_service import (
    build_reset_password_email_html,
    build_verification_email_html,
    reset_password_email_subject,
    verification_email_subject,
)
from lib.services.user_language import (
    normalize_user_language,
    resolve_request_language,
)
from models import User
from tests.helpers import auth_header, create_profile, login_user, register_user, set_tier


def test_normalize_user_language_matches_ai_contract():
    assert normalize_user_language("en") == "en"
    assert normalize_user_language("EN-US") == "en"
    assert normalize_user_language("ar") == "ar"
    assert normalize_user_language("fr") == "en"
    assert normalize_user_language(None) == "en"
    assert normalize_user_language("") == "en"


def test_resolve_request_language_falls_back_to_user(session: Session):
    user = User(
        full_name="Test",
        email="lang.fallback@example.com",
        hashed_password="x",
        birth_date=__import__("datetime").date(2000, 1, 1),
        city="Cairo",
        country="EG",
        language="en",
    )
    assert resolve_request_language(None, user) == "en"
    assert resolve_request_language("", user) == "en"
    assert resolve_request_language("ar", user) == "ar"
    assert resolve_request_language(None, None) == "en"


def test_register_persists_language_default_and_override(client, session: Session):
    # Absent → ar
    r = client.post(
        "/register",
        json={
            "full_name": "A",
            "email": "lang.default@example.com",
            "password": "secret12",
        },
    )
    assert r.status_code == 201, r.text
    assert r.json()["language"] == "ar"
    user = session.exec(
        select(User).where(User.email == "lang.default@example.com")
    ).first()
    assert user is not None
    assert user.language == "ar"

    # Explicit en
    r = client.post(
        "/register",
        json={
            "full_name": "B",
            "email": "lang.en@example.com",
            "password": "secret12",
            "language": "en",
        },
    )
    assert r.status_code == 201, r.text
    assert r.json()["language"] == "en"

    # Unsupported → en
    r = client.post(
        "/register",
        json={
            "full_name": "C",
            "email": "lang.fr@example.com",
            "password": "secret12",
            "language": "fr",
        },
    )
    assert r.status_code == 201, r.text
    assert r.json()["language"] == "en"


def test_me_language_endpoint(client, session: Session):
    email = "lang.me@example.com"
    register_user(client, email=email)
    token = login_user(client, email=email)
    r = client.put(
        "/api/v1/me/language",
        headers=auth_header(token),
        json={"language": "en"},
    )
    assert r.status_code == 200, r.text
    assert r.json()["language"] == "en"
    user = session.exec(select(User).where(User.email == email)).first()
    assert user is not None
    assert user.language == "en"

    r = client.put(
        "/api/v1/me/language",
        headers=auth_header(token),
        json={"language": "de"},
    )
    assert r.status_code == 200
    assert r.json()["language"] == "en"


def test_email_subjects_and_bodies_ar_en_fallback():
    assert "أكّدي" in verification_email_subject("ar")
    assert "confirm" in verification_email_subject("en").lower()
    assert "confirm" in verification_email_subject("fr").lower()  # unsupported → en
    assert "confirm" in verification_email_subject(None).lower()

    assert "كلمة السر" in reset_password_email_subject("ar")
    assert "Reset" in reset_password_email_subject("en")

    ar_html = build_verification_email_html(
        first_name="نور", token="tok1234567890", language="ar"
    )
    en_html = build_verification_email_html(
        first_name="Nora", token="tok1234567890", language="en"
    )
    assert 'lang="ar"' in ar_html and 'dir="rtl"' in ar_html
    assert "أهلاً بيكِ" in ar_html
    assert 'lang="en"' in en_html and 'dir="ltr"' in en_html
    assert "Welcome to Ciloria" in en_html

    ar_reset = build_reset_password_email_html(
        first_name="نور", token="tok1234567890", language="ar"
    )
    en_reset = build_reset_password_email_html(
        first_name="Nora", token="tok1234567890", language="en"
    )
    assert "طلبتِ تغيير كلمة السر" in ar_reset
    assert "Password reset request" in en_reset


def test_forgot_password_uses_request_language_without_persist(
    client, session, monkeypatch
):
    captured: dict = {}

    async def _fake_reset(**kwargs):
        captured.update(kwargs)
        return True

    monkeypatch.setattr(
        "lib.auth_email_routes.send_reset_password_email",
        _fake_reset,
    )

    email = "lang.forgot@example.com"
    register_user(client, email=email)
    user = session.exec(select(User).where(User.email == email)).first()
    assert user is not None
    assert user.language == "ar"

    r = client.post(
        "/auth/forgot-password",
        json={"email": email, "language": "en"},
    )
    assert r.status_code == 200, r.text
    assert captured.get("language") == "en"
    session.refresh(user)
    assert user.language == "ar"


def test_resend_verification_uses_request_language_without_persist(
    client, session, monkeypatch
):
    from datetime import datetime, timedelta

    captured: dict = {}

    async def _fake_issue(user, session, *, language=None):
        captured["language"] = language
        from lib.services.user_language import resolve_request_language

        captured["resolved"] = resolve_request_language(language, user)

    monkeypatch.setattr(
        "lib.auth_email_routes.issue_and_send_verification",
        _fake_issue,
    )

    email = "lang.resend@example.com"
    register_user(client, email=email)
    user = session.exec(select(User).where(User.email == email)).first()
    assert user is not None
    assert user.language == "ar"
    # Clear the register-time resend window so this call is allowed.
    user.verification_token_expiry = datetime.utcnow() - timedelta(hours=1)
    session.add(user)
    session.commit()

    r = client.post(
        "/auth/resend-verification",
        json={"email": email, "language": "en"},
    )
    assert r.status_code == 200, r.text
    assert captured.get("resolved") == "en"
    session.refresh(user)
    assert user.language == "ar"


def test_insights_falls_back_to_user_language(client, session: Session, monkeypatch):
    email = "lang.ai@example.com"
    register_user(client, email=email)
    set_tier(session, email=email, tier="vip")
    token = login_user(client, email=email)
    create_profile(client, token)

    client.put(
        "/api/v1/me/language",
        headers=auth_header(token),
        json={"language": "en"},
    )

    seen: dict = {}

    def _fake_tip(*_a, **kwargs):
        seen["language"] = kwargs.get("language")
        return "English tip"

    monkeypatch.setattr("main.generate_daily_tip", _fake_tip)

    # Omit language query → should use user.language=en
    r = client.get("/insights/today", headers=auth_header(token))
    assert r.status_code == 200, r.text
    assert seen.get("language") == "en"
