"""PROMPT 41C — every earn rule awards half (ceil) of the prior amounts."""

from __future__ import annotations

from lib.services.points_service import (
    SEED_RULES,
    STREAK_MILESTONE_POINTS,
    half_points,
)


def test_half_points_rounds_up_never_zero():
    assert half_points(10) == 5
    assert half_points(20) == 10
    assert half_points(5) == 3
    assert half_points(3) == 2
    assert half_points(1) == 1
    assert half_points(0) == 0
    assert half_points(25) == 13
    assert half_points(30) == 15


def test_seed_rules_are_halved_from_legacy_baseline():
    legacy = {
        "app_open": 5,
        "routine_morning": 10,
        "routine_evening": 10,
        "routine_both_bonus": 5,
        "scan_daily": 3,
        "first_scan": 20,
        "profile_complete": 20,
        "email_verified": 20,
        "first_routine": 20,
        "streak_3": 10,
        "streak_7": 25,
        "streak_14": 50,
        "streak_30": 100,
        "weekly_routine_goal": 30,
        "comfort_checkin": 3,
        "notifications_on": 20,
    }
    by_type = {r["event_type"]: int(r["points"]) for r in SEED_RULES}
    for event, old in legacy.items():
        assert by_type[event] == half_points(old), event
        assert by_type[event] > 0 or old == 0


def test_streak_milestone_map_halved():
    assert STREAK_MILESTONE_POINTS == {3: 5, 7: 13, 14: 25, 30: 50}
