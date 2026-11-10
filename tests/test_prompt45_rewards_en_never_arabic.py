"""PROMPT 45 — English rewards payloads must never contain Arabic script."""

from __future__ import annotations

import re

from sqlmodel import Session, select

from models import Reward
from tests.helpers import auth_header, login_user, register_user

_ARABIC = re.compile(r"[\u0600-\u06FF]")


def test_rewards_language_en_never_returns_arabic_display_text(client, session: Session):
    # Simulate production rows with empty EN columns (pre-backfill leak).
    for row in session.exec(select(Reward)).all():
        row.title_en = ""
        row.description_en = ""
        session.add(row)
    session.commit()

    email = "p45.rewards.en@example.com"
    register_user(client, email=email)
    token = login_user(client, email=email)

    r = client.get(
        "/api/v1/rewards",
        headers=auth_header(token),
        params={"language": "en"},
    )
    assert r.status_code == 200, r.text
    rows = r.json()
    assert rows, "expected seeded rewards"
    for item in rows:
        assert item.get("code"), item
        assert not _ARABIC.search(item.get("title") or ""), item
        assert not _ARABIC.search(item.get("description") or ""), item


def test_rewards_include_stable_codes(client, session: Session):
    email = "p45.rewards.code@example.com"
    register_user(client, email=email)
    token = login_user(client, email=email)
    r = client.get(
        "/api/v1/rewards",
        headers=auth_header(token),
        params={"language": "en"},
    )
    assert r.status_code == 200
    codes = {x.get("code") for x in r.json()}
    assert "discount_coupon" in codes
