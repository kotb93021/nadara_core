"""PROMPT 30E — backfill title_en/description_en for legacy reward rows."""

from __future__ import annotations

import re

from sqlmodel import Session, select

from lib.services.points_service import (
    SEED_REWARDS,
    backfill_reward_english,
    seed_rewards_placeholders,
)
from models import Reward
from tests.helpers import auth_header, login_user, register_user

_ARABIC = re.compile(r"[\u0600-\u06FF]")


def test_legacy_reward_without_en_columns_gets_english_via_backfill(
    client, session: Session
):
    # Simulate a production row created before title_en/description_en existed:
    # wipe English on the seeded placeholder (stable Arabic title key).
    row = session.exec(select(Reward).where(Reward.title == "كوبون خصم")).first()
    assert row is not None
    row.title_en = ""
    row.description_en = ""
    session.add(row)
    session.commit()
    session.refresh(row)
    assert not (row.title_en or "").strip()

    n = backfill_reward_english(session)
    assert n >= 1
    session.refresh(row)
    assert (row.title_en or "").strip() == "Discount coupon"
    assert (row.description_en or "").strip()
    assert not _ARABIC.search(row.title_en)
    assert not _ARABIC.search(row.description_en)

    email = "reward.backfill.en@example.com"
    register_user(client, email=email)
    token = login_user(client, email=email)
    r = client.get(
        "/api/v1/rewards",
        headers=auth_header(token),
        params={"language": "en"},
    )
    assert r.status_code == 200, r.text
    rows = r.json()
    match = next((x for x in rows if x.get("title") == "Discount coupon"), None)
    assert match is not None
    assert not _ARABIC.search(match["title"])
    assert not _ARABIC.search(match.get("description") or "")


def test_backfill_never_overwrites_edited_english(session: Session):
    row = session.exec(select(Reward).where(Reward.title == "كوبون خصم")).first()
    assert row is not None
    row.title_en = "Custom coupon name"
    row.description_en = "Custom description edited by ops"
    session.add(row)
    session.commit()

    backfill_reward_english(session)
    session.refresh(row)
    assert row.title_en == "Custom coupon name"
    assert row.description_en == "Custom description edited by ops"


def test_seed_idempotent_backfills_existing_empty_en(session: Session):
    row = session.exec(select(Reward).where(Reward.title == "مفاجأة")).first()
    assert row is not None
    row.title_en = ""
    row.description_en = ""
    session.add(row)
    session.commit()

    # Old behavior returned 0 when any reward existed — now must fill EN.
    seed_rewards_placeholders(session)
    session.refresh(row)
    assert (row.title_en or "").strip() == "Surprise"
    assert not _ARABIC.search(row.title_en)


def test_seed_rewards_still_inserts_when_table_empty(session: Session):
    for row in session.exec(select(Reward)).all():
        session.delete(row)
    session.commit()
    n = seed_rewards_placeholders(session)
    assert n >= len(SEED_REWARDS)
    rows = session.exec(select(Reward)).all()
    assert len(rows) == len(SEED_REWARDS)
    assert all((r.title_en or "").strip() for r in rows)
