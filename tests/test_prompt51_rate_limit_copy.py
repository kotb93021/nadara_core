"""PROMPT 51 — 429 copy is route-aware.

Per-minute limits (scan, login) → code ``rate_limited`` ("wait a minute").
Longer windows (support 5/hour) → ``rate_limited_long`` with a generic
"try again a bit later" — never "wait a minute".
"""

from __future__ import annotations

import pytest

from main import limiter
from tests.helpers import auth_header, login_user, register_user


@pytest.fixture
def limiter_on():
    was = limiter.enabled
    limiter.enabled = True
    storage = getattr(limiter, "_storage", None)
    reset = getattr(storage, "reset", None)
    if callable(reset):
        reset()
    try:
        yield
    finally:
        limiter.enabled = was
        if callable(reset):
            reset()


def _has_arabic(text: str) -> bool:
    return any("\u0600" <= ch <= "\u06ff" for ch in text)


def test_login_per_minute_limit_uses_rate_limited(client, limiter_on):
    last = None
    for _ in range(11):
        last = client.post(
            "/login",
            json={"email": "nobody.p51@example.com", "password": "wrong-pass-1"},
            headers={"Accept-Language": "en"},
        )
        if last.status_code == 429:
            break
    assert last is not None and last.status_code == 429
    body = last.json()
    assert body["code"] == "rate_limited"
    assert "minute" in body["detail"].lower()
    assert "guidance" in body


def test_support_hourly_limit_uses_rate_limited_long(client, limiter_on):
    email = "p51.support@example.com"
    register_user(client, email=email, password="Test1234!")
    token = login_user(client, email=email, password="Test1234!")
    last = None
    for _ in range(6):
        # Short subject → 400, but SlowAPI still counts the call.
        last = client.post(
            "/support/contact",
            json={"subject": "x", "body": "short"},
            headers={**auth_header(token), "Accept-Language": "en"},
        )
        if last.status_code == 429:
            break
    assert last is not None and last.status_code == 429
    body = last.json()
    assert body["code"] == "rate_limited_long"
    assert body["detail"] == "Too many tries. Please try again a bit later."
    assert "minute" not in body["detail"].lower()
    assert "guidance" in body

    ar = client.post(
        "/support/contact",
        json={"subject": "x", "body": "short"},
        headers={**auth_header(token), "Accept-Language": "ar"},
    )
    assert ar.status_code == 429
    ar_body = ar.json()
    assert ar_body["code"] == "rate_limited_long"
    assert ar_body["detail"] == "حاولتي كتير. جرّبي تاني بعد شوية."
    assert _has_arabic(ar_body["detail"])
