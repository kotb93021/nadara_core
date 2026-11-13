"""PROMPT 54 Step 9 — contract fixtures do not depend on the real calendar day.

Before the freeze, points_summary.json carried today's day_key / week_key, so
every full pytest run rewrote it. Generation now pins the points clock.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone

import pytest

from lib.services import points_service
from tests.contract_normalize import stable_json
from tests.test_prompt46_contract_fixtures import FIXTURE_DIR, build_all_fixtures


@pytest.mark.parametrize(
    "fake_today",
    [datetime(2026, 3, 1, 9, 30), datetime(2027, 8, 20, 22, 15)],
    ids=["2026-03-01", "2027-08-20"],
)
def test_fixtures_identical_under_any_mocked_today(
    client, session, monkeypatch, fake_today
):
    monkeypatch.setattr(points_service, "_utcnow", lambda: fake_today)
    monkeypatch.setattr(
        points_service,
        "_utcnow_aware",
        lambda: fake_today.replace(tzinfo=timezone.utc),
    )
    payloads = build_all_fixtures(client, session, monkeypatch)
    drift = [
        name
        for name, payload in payloads.items()
        if (FIXTURE_DIR / name).read_text(encoding="utf-8") != stable_json(payload)
    ]
    assert drift == []


def test_points_summary_fixture_uses_frozen_day():
    body = json.loads((FIXTURE_DIR / "points_summary.json").read_text(encoding="utf-8"))
    assert body["today"]["day_key"] == "2026-01-15"
    assert body["week"]["week_key"] == "2026-01-10"
