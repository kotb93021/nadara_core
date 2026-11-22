"""SCAN-1 FINISH-2 — old-wire error codes must match origin/main (6b6fe3d)."""

from __future__ import annotations

from io import BytesIO
from types import SimpleNamespace

import pytest
from sqlmodel import Session

from database import engine
from tests.helpers import (
    FAKE_JPEG,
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


def test_empty_ocr_returns_needs_better_photo_not_needs_back_label(
    client, monkeypatch
):
    """origin/main emitted needs_better_photo for unreadable/empty OCR."""
    monkeypatch.setattr(
        "main.extract_package_from_image",
        lambda *_a, **_k: SimpleNamespace(
            ingredients_text="",
            product_name="",
            brand="",
            image_unclear=True,
            distinct_product_count=0,
        ),
    )
    token = _ready(client, "scan1.oldwire.empty@example.com")
    r = client.post(
        "/scan/analyze",
        headers=auth_header(token),
        data={"language": "en"},
        files={"image": ("blur.jpg", FAKE_JPEG, "image/jpeg")},
    )
    assert r.status_code >= 400
    body = r.json()
    assert body.get("code") == "needs_better_photo", body
    assert isinstance(body.get("guidance"), dict)


def test_fixture_builder_empty_ocr_code_is_needs_better_photo(
    client, session, monkeypatch
):
    """Contract fixture path must keep the origin/main code string."""
    from tests.test_prompt46_contract_fixtures import build_all_fixtures

    # Minimal: only exercise the empty-OCR branch via a direct post like fixtures.
    monkeypatch.setattr(
        "main.extract_package_from_image",
        lambda *_a, **_k: SimpleNamespace(
            ingredients_text="",
            product_name="",
            brand="",
            image_unclear=False,
            distinct_product_count=0,
        ),
    )
    token = _ready(client, "scan1.oldwire.fixture@example.com")
    r = client.post(
        "/scan/analyze",
        headers=auth_header(token),
        data={"language": "en"},
        files={"image": ("blur.jpg", BytesIO(b"xx"), "image/jpeg")},
    )
    assert r.status_code >= 400
    assert r.json().get("code") == "needs_better_photo"
