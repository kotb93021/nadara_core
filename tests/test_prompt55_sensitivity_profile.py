"""PROMPT 55A Step 1 — sensitivity_mode + triggers on profile (red first)."""

from __future__ import annotations

from fastapi.testclient import TestClient
from sqlmodel import Session, select

from models import SkinProfile
from tests.helpers import auth_header, create_profile, login_user, register_user


def _register(client: TestClient, email: str) -> str:
    register_user(client, email=email)
    return login_user(client, email=email)


def test_legacy_high_maps_to_mode_all(client: TestClient):
    token = _register(client, "legacy-high@example.com")
    create_profile(client, token)  # sensitivity_level=high
    r = client.get("/profile", headers=auth_header(token))
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["sensitivity_level"] == "high"
    assert body["sensitivity_mode"] == "all"
    assert body["sensitivity_triggers"] == []


def test_legacy_low_maps_to_mode_none(client: TestClient):
    token = _register(client, "legacy-low@example.com")
    r = client.post(
        "/profile",
        headers=auth_header(token),
        json={
            "skin_type": "oily",
            "sensitivity_level": "low",
            "birth_date": "1995-01-01",
            "cycle_length": 28,
            "period_length": 5,
            "cycle_start_date": "2026-08-20",
        },
    )
    assert r.status_code == 200, r.text
    body = r.json()["profile"]
    assert body["sensitivity_mode"] == "none"
    assert body["sensitivity_triggers"] == []
    assert body["sensitivity_level"] == "low"


def test_mode_specific_requires_triggers(client: TestClient):
    token = _register(client, "specific-empty@example.com")
    r = client.post(
        "/profile",
        headers=auth_header(token),
        json={
            "skin_type": "oily",
            "sensitivity_level": "low",
            "sensitivity_mode": "specific",
            "sensitivity_triggers": [],
            "birth_date": "1995-01-01",
            "cycle_length": 28,
            "period_length": 5,
            "cycle_start_date": "2026-08-20",
        },
    )
    assert r.status_code == 422, r.text
    assert r.json()["code"] == "sensitivity_triggers_required"


def test_unknown_trigger_is_422(client: TestClient):
    token = _register(client, "bad-trigger@example.com")
    r = client.post(
        "/profile",
        headers=auth_header(token),
        json={
            "skin_type": "oily",
            "sensitivity_level": "low",
            "sensitivity_mode": "specific",
            "sensitivity_triggers": ["fragrance", "bleach"],
            "birth_date": "1995-01-01",
            "cycle_length": 28,
            "period_length": 5,
            "cycle_start_date": "2026-08-20",
        },
    )
    assert r.status_code == 422, r.text
    assert r.json()["code"] == "invalid_sensitivity_trigger"


def test_mode_specific_persists_and_derives_low_level(client: TestClient, session: Session):
    token = _register(client, "specific-ok@example.com")
    r = client.post(
        "/profile",
        headers=auth_header(token),
        json={
            "skin_type": "combination",
            "sensitivity_level": "high",  # ignored when mode present
            "sensitivity_mode": "specific",
            "sensitivity_triggers": ["fragrance", "acids"],
            "birth_date": "1995-01-01",
            "cycle_length": 28,
            "period_length": 5,
            "cycle_start_date": "2026-08-20",
        },
    )
    assert r.status_code == 200, r.text
    body = r.json()["profile"]
    assert body["sensitivity_mode"] == "specific"
    assert body["sensitivity_triggers"] == ["fragrance", "acids"]
    assert body["sensitivity_level"] == "low"

    row = session.exec(select(SkinProfile)).first()
    assert row is not None
    assert row.sensitivity_mode == "specific"
    assert row.sensitivity_triggers == ["fragrance", "acids"]


def test_mode_none_clears_triggers(client: TestClient):
    token = _register(client, "clear-triggers@example.com")
    client.post(
        "/profile",
        headers=auth_header(token),
        json={
            "skin_type": "dry",
            "sensitivity_level": "low",
            "sensitivity_mode": "specific",
            "sensitivity_triggers": ["retinoids"],
            "birth_date": "1995-01-01",
            "cycle_length": 28,
            "period_length": 5,
            "cycle_start_date": "2026-08-20",
        },
    )
    r = client.post(
        "/profile",
        headers=auth_header(token),
        json={
            "skin_type": "dry",
            "sensitivity_level": "low",
            "sensitivity_mode": "none",
            "sensitivity_triggers": ["retinoids"],
            "birth_date": "1995-01-01",
            "cycle_length": 28,
            "period_length": 5,
            "cycle_start_date": "2026-08-20",
        },
    )
    assert r.status_code == 200, r.text
    body = r.json()["profile"]
    assert body["sensitivity_mode"] == "none"
    assert body["sensitivity_triggers"] == []
