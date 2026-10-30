"""PROMPT 29 — language=en content has no Arabic; unknown → English."""

from __future__ import annotations

import re

from sqlmodel import Session, select

from lib.services.points_service import seed_rewards_placeholders
from lib.services.user_language import normalize_user_language
from models import Reward
from tests.helpers import auth_header, login_user, register_user

_ARABIC = re.compile(r"[\u0600-\u06FF]")


def test_unknown_language_normalizes_to_english_not_arabic():
    assert normalize_user_language("fr") == "en"
    assert normalize_user_language("de-DE") == "en"
    assert normalize_user_language("zh") == "en"
    assert normalize_user_language("ar") == "ar"
    assert normalize_user_language("ar-EG") == "ar"


def test_rewards_catalog_language_en_has_no_arabic(client, session: Session):
    seed_rewards_placeholders(session)
    email = "lang.rewards.en@example.com"
    register_user(client, email=email)
    token = login_user(client, email=email)
    client.put(
        "/api/v1/me/language",
        headers=auth_header(token),
        json={"language": "en"},
    )
    r = client.get(
        "/api/v1/rewards",
        headers=auth_header(token),
        params={"language": "en"},
    )
    assert r.status_code == 200, r.text
    rows = r.json()
    assert rows, "expected seeded rewards"
    for row in rows:
        assert not _ARABIC.search(row.get("title") or "")
        assert not _ARABIC.search(row.get("description") or "")


def test_rewards_catalog_language_ar_stays_arabic(client, session: Session):
    seed_rewards_placeholders(session)
    email = "lang.rewards.ar@example.com"
    register_user(client, email=email)
    token = login_user(client, email=email)
    r = client.get(
        "/api/v1/rewards",
        headers=auth_header(token),
        params={"language": "ar"},
    )
    assert r.status_code == 200, r.text
    rows = r.json()
    assert rows
    assert any(_ARABIC.search(row.get("title") or "") for row in rows)


def test_rewards_unknown_language_falls_back_to_english(client, session: Session):
    seed_rewards_placeholders(session)
    email = "lang.rewards.fr@example.com"
    register_user(client, email=email)
    token = login_user(client, email=email)
    r = client.get(
        "/api/v1/rewards",
        headers=auth_header(token),
        params={"language": "fr"},
    )
    assert r.status_code == 200, r.text
    for row in r.json():
        assert not _ARABIC.search(row.get("title") or "")
        assert not _ARABIC.search(row.get("description") or "")
