"""Country sync + hotline template gating (country_source aware)."""

from __future__ import annotations

from datetime import datetime

from sqlmodel import select

from lib.services.chat_service import detect_distress
from lib.services.chat_templates import (
    CRISIS_EGYPT,
    CRISIS_UNKNOWN,
    MILD_DISTRESS_EGYPT,
    MILD_DISTRESS_UNKNOWN,
    use_egypt_hotlines,
)
from models import User
from tests.helpers import (
    auth_header,
    create_profile,
    login_user,
    register_user,
)


def test_use_egypt_hotlines_requires_source():
    assert use_egypt_hotlines(country_code="EG", country_source="device_region")
    assert not use_egypt_hotlines(country_code="EG", country_source=None)
    assert not use_egypt_hotlines(country_code="EG", country_source="")
    assert not use_egypt_hotlines(country_code="SA", country_source="device_region")


def test_crisis_eg_with_device_region():
    r = detect_distress(
        "عايزة أموت",
        country_code="EG",
        country_source="device_region",
    )
    assert r is not None
    assert r.reply == CRISIS_EGYPT


def test_crisis_eg_null_source_uses_unknown():
    r = detect_distress(
        "عايزة أموت",
        country_code="EG",
        country_source=None,
    )
    assert r is not None
    assert r.reply == CRISIS_UNKNOWN


def test_crisis_sa_uses_unknown():
    r = detect_distress(
        "عايزة أموت",
        country_code="SA",
        country_source="device_region",
    )
    assert r is not None
    assert r.reply == CRISIS_UNKNOWN


def test_mild_eg_null_source_unknown():
    r = detect_distress(
        "ماليش لازمة",
        country_code="EG",
        country_source=None,
    )
    assert r is not None
    assert r.reply == MILD_DISTRESS_UNKNOWN


def test_mild_eg_with_source():
    r = detect_distress(
        "ماليش لازمة",
        country_code="EG",
        country_source="device_region",
    )
    assert r is not None
    assert r.reply == MILD_DISTRESS_EGYPT


def test_user_set_not_overwritten_by_device_region(client, session):
    email = "country.userset@example.com"
    register_user(client, email=email)
    token = login_user(client, email=email)
    create_profile(client, token)
    headers = auth_header(token)

    first = client.put(
        "/api/v1/me/country",
        headers=headers,
        json={"country": "SA", "source": "user_set"},
    )
    assert first.status_code == 200, first.text
    assert first.json()["country"] == "SA"
    assert first.json()["country_source"] == "user_set"
    assert first.json()["updated"] is True

    second = client.put(
        "/api/v1/me/country",
        headers=headers,
        json={"country": "EG", "source": "device_region"},
    )
    assert second.status_code == 200, second.text
    body = second.json()
    assert body["updated"] is False
    assert body["country"] == "SA"
    assert body["country_source"] == "user_set"

    user = session.exec(select(User).where(User.email == email)).first()
    assert user is not None
    assert user.country == "SA"
    assert user.country_source == "user_set"


def test_invalid_country_code_ignored(client, session):
    email = "country.invalid@example.com"
    register_user(client, email=email)
    token = login_user(client, email=email)
    create_profile(client, token)
    headers = auth_header(token)

    client.put(
        "/api/v1/me/country",
        headers=headers,
        json={"country": "EG", "source": "device_region"},
    )
    bad = client.put(
        "/api/v1/me/country",
        headers=headers,
        json={"country": "EGYPT", "source": "device_region"},
    )
    assert bad.status_code == 200, bad.text
    assert bad.json()["updated"] is False
    assert bad.json()["country"] == "EG"

    user = session.exec(select(User).where(User.email == email)).first()
    assert user is not None
    assert user.country == "EG"


def test_device_region_sync_sets_source(client, session):
    email = "country.device@example.com"
    register_user(client, email=email)
    token = login_user(client, email=email)
    create_profile(client, token)
    headers = auth_header(token)

    resp = client.patch(
        "/api/v1/me/country",
        headers=headers,
        json={"country": "ae", "source": "device_region"},
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["country"] == "AE"
    assert resp.json()["country_source"] == "device_region"
    assert resp.json()["updated"] is True

    user = session.exec(select(User).where(User.email == email)).first()
    assert user is not None
    assert user.country == "AE"
    assert user.country_source == "device_region"
    assert isinstance(user.country_updated_at, datetime)
