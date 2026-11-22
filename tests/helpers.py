"""Reusable helpers for Nadara Core integration tests."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from typing import Any

from fastapi.testclient import TestClient
from sqlmodel import Session, select

from models import User

# Minimal JPEG-ish bytes for multipart /scan/analyze (OCR is always mocked).
FAKE_JPEG = b"\xff\xd8\xff\xe0\x00\x10JFIF" + b"\x00" * 64


def mock_ocr_package(
    monkeypatch,
    ingredients_text: str = "",
    product_name: str = "",
    brand: str = "",
    image_unclear: bool = False,
) -> None:
    """Monkeypatch main.extract_package_from_image with a fixed OCR result."""
    monkeypatch.setattr(
        "main.extract_package_from_image",
        lambda *_a, **_k: SimpleNamespace(
            ingredients_text=ingredients_text,
            product_name=product_name,
            brand=brand,
            image_unclear=image_unclear,
        ),
    )


def post_scan_analyze(
    client: TestClient,
    token: str,
    monkeypatch,
    *,
    language: str = "en",
    ingredients_text: str = "",
    product_name: str = "",
    brand: str = "",
    image_unclear: bool = False,
    **extra: Any,
):
    """Mock OCR, then POST /scan/analyze with an image + language form field."""
    mock_ocr_package(
        monkeypatch,
        ingredients_text=ingredients_text,
        product_name=product_name,
        brand=brand,
        image_unclear=image_unclear,
    )
    files = extra.pop(
        "files",
        {"image": ("scan.jpg", FAKE_JPEG, "image/jpeg")},
    )
    data = {"language": language}
    if "data" in extra:
        data.update(extra.pop("data") or {})
    return client.post(
        "/scan/analyze",
        headers=auth_header(token),
        data=data,
        files=files,
        **extra,
    )


def register_user(
    client: TestClient,
    *,
    email: str,
    password: str = "Test1234!",
    full_name: str = "Test User",
) -> dict:
    response = client.post(
        "/register",
        json={
            "email": email,
            "password": password,
            "full_name": full_name,
            "birth_date": "1995-01-01",
            "city": "Cairo",
            "country": "EG",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def login_user(
    client: TestClient, *, email: str, password: str = "Test1234!"
) -> str:
    response = client.post(
        "/login",
        json={"email": email, "password": password},
    )
    assert response.status_code == 200, response.text
    token = response.json()["access_token"]
    assert token
    return token


def auth_header(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def create_profile(client: TestClient, token: str) -> dict:
    response = client.post(
        "/profile",
        headers=auth_header(token),
        json={
            "skin_type": "oily",
            "sensitivity_level": "high",
            "birth_date": "1995-01-01",
            "cycle_length": 28,
            "period_length": 5,
            "cycle_start_date": "2026-08-20",
        },
    )
    assert response.status_code == 200, response.text
    return response.json()


def set_tier(
    session: Session,
    *,
    email: str,
    tier: str,
    days: int = 30,
) -> User:
    user = session.exec(select(User).where(User.email == email)).first()
    assert user is not None
    user.subscription_tier = tier
    user.is_premium = tier in {"standard", "vip", "luxury"}
    if tier == "free":
        user.subscription_expires_at = None
    else:
        user.subscription_expires_at = datetime.now(timezone.utc).replace(
            tzinfo=None
        ) + timedelta(days=days)
    session.add(user)
    session.commit()
    session.refresh(user)
    return user


def user_by_email(session: Session, email: str) -> User:
    user = session.exec(select(User).where(User.email == email)).first()
    assert user is not None
    return user


# ---------------------------------------------------------------------------
# SCAN-1 — photograph-only analyze helper (no Form ingredients_text)
# ---------------------------------------------------------------------------

FAKE_JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 64


def mock_ocr_package(
    monkeypatch,
    *,
    ingredients_text: str = "",
    product_name: str = "",
    brand: str = "",
    image_unclear: bool = False,
) -> None:
    """Stub main.extract_package_from_image for photo-only /scan/analyze tests."""
    from types import SimpleNamespace

    def _fake(*_a, **_k):
        return SimpleNamespace(
            ingredients_text=ingredients_text,
            product_name=product_name,
            brand=brand,
            image_unclear=image_unclear,
        )

    monkeypatch.setattr("main.extract_package_from_image", _fake)


def post_scan_analyze(
    client: TestClient,
    token: str,
    monkeypatch,
    *,
    language: str = "en",
    ingredients_text: str = "",
    product_name: str = "",
    brand: str = "",
    image_unclear: bool = False,
    mock_ocr: bool = True,
):
    """POST /scan/analyze with a fake image; optionally stub OCR to return INCI."""
    if mock_ocr:
        mock_ocr_package(
            monkeypatch,
            ingredients_text=ingredients_text,
            product_name=product_name,
            brand=brand,
            image_unclear=image_unclear,
        )
    return client.post(
        "/scan/analyze",
        headers=auth_header(token),
        data={"language": language},
        files={"image": ("x.jpg", FAKE_JPEG, "image/jpeg")},
    )
