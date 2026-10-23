"""Reusable helpers for Nadara Core integration tests."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient
from sqlmodel import Session, select

from models import User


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
