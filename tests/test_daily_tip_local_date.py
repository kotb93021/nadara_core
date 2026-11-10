"""PROMPT 41A — daily tip cache keyed by user + LOCAL calendar date + language."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

import ai_service
from ai_service import generate_daily_tip, tip_cache_key
from content_cache import daily_tip_cache
from lib.services.points_service import local_date_for


def _fake_response(tip: str) -> SimpleNamespace:
    return SimpleNamespace(
        parsed=SimpleNamespace(tip=tip),
        text=json.dumps({"tip": tip}),
    )


@pytest.fixture(autouse=True)
def _clear_tip_cache():
    daily_tip_cache.clear()
    yield
    daily_tip_cache.clear()


def test_cache_key_is_user_local_date_language():
    key = tip_cache_key(user_id=42, local_date="2026-11-10", language="en")
    assert key == "tip|v3|42|2026-11-10|en"
    assert tip_cache_key(user_id=42, local_date="2026-11-10", language="ar") != key
    assert tip_cache_key(user_id=7, local_date="2026-11-10", language="en") != key
    assert tip_cache_key(user_id=42, local_date="2026-11-11", language="en") != key


def test_tip_reused_same_local_day_different_utc_hours(monkeypatch):
    calls: list[str] = []

    def _fake_generate(*, operation, model, contents, config):
        calls.append(contents)
        return _fake_response(f"tip-{len(calls)}")

    monkeypatch.setattr(ai_service, "_generate_content_logged", _fake_generate)

    tip1 = generate_daily_tip(
        "oily",
        "luteal",
        language="en",
        user_id=9,
        local_date="2026-11-10",
        user_name="Sara",
    )
    tip2 = generate_daily_tip(
        "oily",
        "luteal",
        language="en",
        user_id=9,
        local_date="2026-11-10",
        user_name="Sara",
        temperature=30.0,  # weather must not bust same-day cache
    )
    assert tip1 == tip2 == "tip-1"
    assert len(calls) == 1


def test_tip_changes_when_local_date_rolls(monkeypatch):
    calls: list[str] = []

    def _fake_generate(*, operation, model, contents, config):
        calls.append(contents)
        return _fake_response(f"day-{len(calls)}")

    monkeypatch.setattr(ai_service, "_generate_content_logged", _fake_generate)

    tip_a = generate_daily_tip(
        "dry",
        "follicular",
        language="en",
        user_id=3,
        local_date="2026-11-10",
    )
    tip_b = generate_daily_tip(
        "dry",
        "follicular",
        language="en",
        user_id=3,
        local_date="2026-11-11",
    )
    assert tip_a == "day-1"
    assert tip_b == "day-2"
    assert tip_a != tip_b
    assert len(calls) == 2


def test_utc_plus2_vs_plus3_near_midnight_different_local_dates():
    # 2026-11-10 22:30 UTC → +2 => Nov 11 00:30; +3 => Nov 11 01:30 (same day)
    # Use a moment that splits: 2026-11-10 21:30 UTC
    #   +2 → 2026-11-10 23:30
    #   +3 → 2026-11-11 00:30
    utc_moment = datetime(2026, 11, 10, 21, 30, tzinfo=timezone.utc)
    d_plus2 = local_date_for(utc_moment, 120)
    d_plus3 = local_date_for(utc_moment, 180)
    assert d_plus2.isoformat() == "2026-11-10"
    assert d_plus3.isoformat() == "2026-11-11"
    assert tip_cache_key(user_id=1, local_date=d_plus2.isoformat(), language="en") != tip_cache_key(
        user_id=1, local_date=d_plus3.isoformat(), language="en"
    )


def test_dst_spring_forward_uses_provided_local_date(monkeypatch):
    """Client owns local calendar date; server trusts YYYY-MM-DD even on DST days."""
    calls: list[str] = []

    def _fake_generate(*, operation, model, contents, config):
        calls.append(contents)
        return _fake_response("dst-tip")

    monkeypatch.setattr(ai_service, "_generate_content_logged", _fake_generate)

    # US DST spring-forward example date (2026-03-08).
    tip = generate_daily_tip(
        "normal",
        "normal",
        language="en",
        user_id=55,
        local_date="2026-03-08",
        tz_offset_minutes=-240,  # EDT after jump
    )
    assert tip == "dst-tip"
    tip2 = generate_daily_tip(
        "normal",
        "normal",
        language="en",
        user_id=55,
        local_date="2026-03-08",
        tz_offset_minutes=-300,  # EST before jump — same local_date still hits
    )
    assert tip2 == tip
    assert len(calls) == 1


def test_resolve_local_date_from_offset_when_client_omits_date():
    from main import resolve_tip_local_date

    utc_moment = datetime(2026, 11, 10, 21, 30, tzinfo=timezone.utc)
    assert resolve_tip_local_date(
        local_date=None,
        tz_offset_minutes=180,
        now_utc=utc_moment,
    ) == "2026-11-11"
    assert resolve_tip_local_date(
        local_date="2026-11-09",
        tz_offset_minutes=180,
        now_utc=utc_moment,
    ) == "2026-11-09"
