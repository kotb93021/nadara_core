"""PROMPT 46B — every product-scan failure carries additive guidance."""

from __future__ import annotations

import asyncio
from io import BytesIO

from fastapi.testclient import TestClient
from sqlmodel import Session

from tests.helpers import (
    auth_header,
    create_profile,
    login_user,
    register_user,
    set_tier,
)


def _ready(client: TestClient, session: Session, email: str) -> str:
    register_user(client, email=email, full_name="Scan Err")
    set_tier(session, email=email, tier="vip")
    token = login_user(client, email=email)
    create_profile(client, token)
    return token


def _assert_guidance(body: dict) -> None:
    assert body.get("detail")
    assert body.get("code")
    g = body.get("guidance")
    assert isinstance(g, dict), body
    look = g.get("look_for") or []
    assert look, body
    assert str(g.get("why") or "").strip() or look
    assert str(g.get("scan_next") or "").strip()


def test_needs_better_photo_has_guidance(client, session, monkeypatch):
    class _Empty:
        product_name = ""
        brand = ""
        ingredients_text = ""

    monkeypatch.setattr(
        "main.extract_package_from_image", lambda *_a, **_k: _Empty()
    )
    tok = _ready(client, session, "p46b.photo@example.com")
    r = client.post(
        "/scan/analyze",
        headers=auth_header(tok),
        data={"language": "en"},
        files={"image": ("x.jpg", BytesIO(b"xx"), "image/jpeg")},
    )
    assert r.status_code == 400
    _assert_guidance(r.json())
    assert r.json()["code"] == "needs_better_photo"  # FINISH-2 restore origin/main wire


def test_empty_image_has_guidance(client, session):
    tok = _ready(client, session, "p46b.empty@example.com")
    r = client.post(
        "/scan/analyze",
        headers=auth_header(tok),
        data={"language": "en"},
        files={"image": ("x.jpg", BytesIO(b""), "image/jpeg")},
    )
    assert r.status_code == 400
    body = r.json()
    assert body["code"] == "empty_image"
    _assert_guidance(body)


def test_scan_timeout_has_guidance(client, session, monkeypatch):
    from tests.helpers import post_scan_analyze

    async def _timeout(*_a, **_k):
        raise asyncio.TimeoutError()

    monkeypatch.setattr("main._analyze_ingredients_with_retry", _timeout)
    tok = _ready(client, session, "p46b.timeout@example.com")
    r = post_scan_analyze(
        client,
        tok,
        monkeypatch,
        language="en",
        ingredients_text=(
            "Aqua, Glycerin, Dimethicone, Sodium Hyaluronate, Phenoxyethanol, "
            "Carbomer, Tocopherol, Panthenol, Niacinamide, Cetyl Alcohol, "
            "Stearic Acid, Xanthan Gum"
        ),
        product_name="X",
    )
    assert r.status_code == 504
    body = r.json()
    assert body["code"] == "scan_timeout"
    _assert_guidance(body)


def test_ai_failure_has_guidance(client, session, monkeypatch):
    from tests.helpers import post_scan_analyze

    async def _boom(*_a, **_k):
        raise RuntimeError("down")

    monkeypatch.setattr("main._analyze_ingredients_with_retry", _boom)
    tok = _ready(client, session, "p46b.ai@example.com")
    r = post_scan_analyze(
        client,
        tok,
        monkeypatch,
        language="ar",
        ingredients_text=(
            "Aqua, Glycerin, Dimethicone, Sodium Hyaluronate, Phenoxyethanol, "
            "Carbomer, Tocopherol, Panthenol, Niacinamide, Cetyl Alcohol, "
            "Stearic Acid, Xanthan Gum"
        ),
        product_name="Y",
    )
    assert r.status_code == 502
    body = r.json()
    assert body["code"] == "server_error_retry"
    _assert_guidance(body)
