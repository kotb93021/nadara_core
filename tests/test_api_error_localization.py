"""Localized API errors: detail string + stable code; ar/en by request language."""

from __future__ import annotations

import re
import uuid

from lib.services.api_errors import (
    ERROR_CATALOG,
    catalog_size,
    localize_error,
    resolve_error_language,
)
from tests.helpers import auth_header, create_profile, login_user, register_user, set_tier

_AR_RE = re.compile(r"[\u0600-\u06FF]")


def test_catalog_has_inventoried_codes():
    assert catalog_size() >= 30
    for code in (
        "email_already_registered",
        "invalid_credentials",
        "invalid_token",
        "token_expired",
        "reset_link_invalid",
        "empty_image",
        "routine_needs_product",
        "promo_code_invalid",
        "profile_not_found",
        "message_required",
    ):
        assert code in ERROR_CATALOG
        assert ERROR_CATALOG[code]["ar"]
        assert ERROR_CATALOG[code]["en"]
        assert not _AR_RE.search(ERROR_CATALOG[code]["en"])


def test_resolve_error_language_rules():
    assert resolve_error_language(language="ar") == "ar"
    assert resolve_error_language(language="en") == "en"
    assert resolve_error_language(language="fr") == "en"
    assert resolve_error_language(language="de-DE") == "en"
    assert resolve_error_language(language=None) == "ar"  # legacy default
    assert resolve_error_language(accept_language="ar-EG,en;q=0.8") == "ar"
    assert resolve_error_language(accept_language="en-US,en;q=0.9") == "en"


def test_localize_unknown_language_is_english():
    en = localize_error("invalid_credentials", "xyz")
    assert not _AR_RE.search(en)
    assert localize_error("invalid_credentials", "ar") != en


def _assert_en_detail(body: dict):
    assert "code" in body
    detail = body.get("detail")
    assert isinstance(detail, str)
    assert not _AR_RE.search(detail), detail


def _assert_ar_detail(body: dict):
    assert "code" in body
    detail = body.get("detail")
    assert isinstance(detail, str)
    assert _AR_RE.search(detail), detail


def test_auth_login_language_en(client):
    r = client.post(
        "/login?language=en",
        json={"email": "nobody@example.com", "password": "wrong-pass-99"},
    )
    assert r.status_code == 401
    _assert_en_detail(r.json())
    assert r.json()["code"] == "invalid_credentials"


def test_auth_login_language_ar(client):
    r = client.post(
        "/login?language=ar",
        json={"email": "nobody@example.com", "password": "wrong-pass-99"},
    )
    assert r.status_code == 401
    _assert_ar_detail(r.json())


def test_auth_login_legacy_no_language_stays_arabic(client):
    r = client.post(
        "/login",
        json={"email": "nobody@example.com", "password": "wrong-pass-99"},
    )
    assert r.status_code == 401
    body = r.json()
    assert isinstance(body.get("detail"), str)
    assert _AR_RE.search(body["detail"])
    assert body.get("code") == "invalid_credentials"


def test_verification_email_registered_en(client):
    email = f"sara_err_{uuid.uuid4().hex[:8]}@example.com"
    register_user(client, email=email)
    r = client.post(
        "/register?language=en",
        json={
            "full_name": "Sara",
            "email": email,
            "password": "Test1234!",
            "birth_date": "1995-01-01",
            "city": "Cairo",
            "country": "EG",
            "language": "en",
        },
    )
    assert r.status_code == 400
    _assert_en_detail(r.json())
    assert r.json()["code"] == "email_already_registered"


def test_password_reset_invalid_en(client):
    r = client.post(
        "/auth/reset-password?language=en",
        json={"token": "not-a-real-token-xxxxxxxx", "new_password": "Password1!"},
    )
    assert r.status_code == 400
    _assert_en_detail(r.json())
    assert r.json()["code"] == "reset_link_invalid"


def test_scan_empty_image_en(client, session):
    email = f"scan_err_{uuid.uuid4().hex[:8]}@example.com"
    register_user(client, email=email)
    token = login_user(client, email=email)
    set_tier(session, email=email, tier="standard")
    create_profile(client, token)
    r = client.post(
        "/scan/analyze?language=en",
        headers=auth_header(token),
        files={"image": ("x.jpg", b"", "image/jpeg")},
        data={"skin_type": "oily"},
    )
    assert r.status_code == 400
    _assert_en_detail(r.json())
    assert r.json()["code"] == "empty_image"


def test_routine_needs_product_en(client, session):
    email = f"routine_err_{uuid.uuid4().hex[:8]}@example.com"
    register_user(client, email=email)
    token = login_user(client, email=email)
    set_tier(session, email=email, tier="standard")
    create_profile(client, token)
    r = client.post(
        "/routine/from-products?language=en",
        headers=auth_header(token),
        json={"products": [], "language": "en"},
    )
    assert r.status_code == 400
    body = r.json()
    assert body.get("code") == "routine_needs_product"
    _assert_en_detail(body)


def test_chat_message_required_en(client, session):
    email = f"chat_err_{uuid.uuid4().hex[:8]}@example.com"
    register_user(client, email=email)
    token = login_user(client, email=email)
    set_tier(session, email=email, tier="standard")
    r = client.post(
        "/api/v1/chat/messages?language=en",
        headers=auth_header(token),
        json={"message": "   ", "source": "home", "language": "en"},
    )
    assert r.status_code == 422
    body = r.json()
    assert body.get("code") == "message_required"
    _assert_en_detail(body)


def test_promo_invalid_en(client, session):
    email = f"promo_err_{uuid.uuid4().hex[:8]}@example.com"
    register_user(client, email=email)
    token = login_user(client, email=email)
    r = client.post(
        "/api/v1/promo/redeem?language=en",
        headers=auth_header(token),
        json={"code": "NOTREAL"},
    )
    assert r.status_code == 400
    body = r.json()
    assert body.get("code") == "promo_code_invalid"
    _assert_en_detail(body)


def test_onboarding_profile_missing_en(client, session):
    email = f"prof_err_{uuid.uuid4().hex[:8]}@example.com"
    register_user(client, email=email)
    token = login_user(client, email=email)
    r = client.get("/profile?language=en", headers=auth_header(token))
    assert r.status_code == 404
    body = r.json()
    assert body.get("code") == "profile_not_found"
    _assert_en_detail(body)


def test_accept_language_en_header(client):
    r = client.post(
        "/login",
        headers={"Accept-Language": "en-US,en;q=0.9"},
        json={"email": "nobody@example.com", "password": "wrong-pass-99"},
    )
    assert r.status_code == 401
    _assert_en_detail(r.json())
