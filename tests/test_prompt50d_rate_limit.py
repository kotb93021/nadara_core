"""PROMPT 50D — /scan/analyze 10/minute keyed by user id; 429 envelope."""

from __future__ import annotations

import io

from sqlmodel import Session, select

from database import engine
from main import limiter
from models import ScanHistory, User
from tests.helpers import (
    auth_header,
    create_profile,
    login_user,
    register_user,
    set_tier,
)


def _ready(client, email: str) -> str:
    try:
        register_user(client, email=email, password="Test1234!")
    except AssertionError:
        pass
    token = login_user(client, email=email, password="Test1234!")
    try:
        create_profile(client, token)
    except AssertionError:
        pass
    with Session(engine) as s:
        set_tier(s, email=email, tier="vip", days=30)
    return token


def _tiny_png() -> bytes:
    return (
        b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
        b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc\xf8\x0f"
        b"\x00\x00\x01\x01\x00\x05\x18\xd8N\x00\x00\x00\x00IEND\xaeB`\x82"
    )


def test_two_users_same_ip_do_not_share_scan_rate_bucket(client):
    from lib.limiter import user_or_ip_key
    from starlette.requests import Request

    def _req(auth: str) -> Request:
        scope = {
            "type": "http",
            "asgi": {"version": "3.0"},
            "http_version": "1.1",
            "method": "POST",
            "scheme": "http",
            "path": "/scan/analyze",
            "raw_path": b"/scan/analyze",
            "query_string": b"",
            "headers": [
                (b"authorization", auth.encode()),
                (b"x-forwarded-for", b"203.0.113.50, 10.0.0.1"),
            ],
            "client": ("10.0.0.1", 12345),
            "server": ("test", 80),
        }
        return Request(scope)

    tok_a = _ready(client, "p50d.rate.a@example.com")
    tok_b = _ready(client, "p50d.rate.b@example.com")
    key_a = user_or_ip_key(_req(f"Bearer {tok_a}"))
    key_b = user_or_ip_key(_req(f"Bearer {tok_b}"))
    assert key_a.startswith("user:")
    assert key_b.startswith("user:")
    assert key_a != key_b


def test_11th_scan_in_minute_returns_429_envelope_no_history(client, monkeypatch):
    class _Front:
        product_name = "CeraVe Moisturising Cream"
        brand = "CeraVe"
        ingredients_text = ""
        image_unclear = False

    monkeypatch.setattr(
        "main.extract_package_from_image", lambda *_a, **_k: _Front()
    )
    monkeypatch.setattr(
        "main.resolve_ingredients_by_product_identity",
        lambda *_a, **_k: None,
    )

    was_enabled = limiter.enabled
    limiter.enabled = True
    storage = getattr(limiter, "_storage", None)
    if storage is not None:
        for meth in ("reset", "clear"):
            fn = getattr(storage, meth, None)
            if callable(fn):
                try:
                    fn()
                except Exception:
                    pass
                break

    try:
        email = "p50d.rate.burst@example.com"
        token = _ready(client, email)
        headers = {
            **auth_header(token),
            "X-Forwarded-For": "198.51.100.9, 10.1.1.1",
            "Accept-Language": "en",
        }
        png = _tiny_png()
        ok_count = 0
        body_429 = None
        for i in range(12):
            r = client.post(
                "/scan/analyze",
                headers=headers,
                files={"image": (f"p{i}.png", io.BytesIO(png), "image/png")},
                data={"language": "en"},
            )
            if r.status_code == 429:
                body_429 = r.json()
                break
            if r.status_code < 400:
                ok_count += 1

        assert body_429 is not None, f"never hit 429 after burst; ok={ok_count}"
        assert body_429.get("code") == "rate_limited"
        assert isinstance(body_429.get("detail"), str) and body_429["detail"]
        assert "guidance" in body_429
        detail_l = body_429["detail"].lower()
        assert "wait" in detail_l or "minute" in detail_l

        r_ar = client.post(
            "/scan/analyze",
            headers={**headers, "Accept-Language": "ar"},
            files={"image": ("p429ar.png", io.BytesIO(png), "image/png")},
            data={"language": "ar"},
        )
        assert r_ar.status_code == 429
        ar_body = r_ar.json()
        assert ar_body.get("code") == "rate_limited"
        detail_ar = ar_body.get("detail") or ""
        assert any("\u0600" <= ch <= "\u06ff" for ch in detail_ar)

        with Session(engine) as s:
            user = s.exec(select(User).where(User.email == email)).first()
            assert user is not None
            user_rows = s.exec(
                select(ScanHistory).where(ScanHistory.user_id == user.user_id)
            ).all()
            # At most one bucket of successful scans; 429s create nothing.
            assert len(user_rows) <= 10
            assert len(user_rows) == ok_count
    finally:
        limiter.enabled = was_enabled
