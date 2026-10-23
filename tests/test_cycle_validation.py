"""API Field bounds for cycle/period lengths + phase math regression."""

from __future__ import annotations

from datetime import date, timedelta

from models import compute_cycle_phase

from tests.helpers import auth_header, login_user, register_user


def _phase_on_day_index(
    day_index: int, *, cycle_length: int = 28, period_length: int = 5
) -> str:
    today = date(2026, 10, 22)
    start = today - timedelta(days=day_index)
    return compute_cycle_phase(
        cycle_start_date=start,
        cycle_length=cycle_length,
        period_length=period_length,
        today=today,
    )


def test_profile_rejects_invalid_cycle_length(client):
    register_user(client, email="cycle.bad@example.com")
    token = login_user(client, email="cycle.bad@example.com")
    headers = auth_header(token)

    for bad_length in (0, 3, 200):
        response = client.post(
            "/profile",
            headers=headers,
            json={
                "skin_type": "oily",
                "sensitivity_level": "high",
                "birth_date": "1995-01-01",
                "cycle_length": bad_length,
                "period_length": 5,
                "cycle_start_date": "2026-08-20",
            },
        )
        assert response.status_code == 422, (
            f"cycle_length={bad_length} should be 422, got {response.status_code}"
        )


def test_profile_rejects_invalid_period_length(client):
    register_user(client, email="period.bad@example.com")
    token = login_user(client, email="period.bad@example.com")
    response = client.post(
        "/profile",
        headers=auth_header(token),
        json={
            "skin_type": "oily",
            "sensitivity_level": "normal",
            "birth_date": "1995-01-01",
            "cycle_length": 28,
            "period_length": 1,
            "cycle_start_date": "2026-08-20",
        },
    )
    assert response.status_code == 422


def test_compute_cycle_phase_windows():
    # Server source of truth: menstrual / follicular[period,13) / ovulation[13,16) / luteal
    assert _phase_on_day_index(0) == "menstrual"
    assert _phase_on_day_index(4) == "menstrual"
    assert _phase_on_day_index(5) == "follicular"
    assert _phase_on_day_index(12) == "follicular"
    assert _phase_on_day_index(13) == "ovulation"
    assert _phase_on_day_index(14) == "ovulation"
    assert _phase_on_day_index(15) == "ovulation"
    assert _phase_on_day_index(16) == "luteal"
    # length=35 dayIndex=14 must stay ovulation (client/server unification)
    assert _phase_on_day_index(14, cycle_length=35) == "ovulation"


def test_compute_cycle_phase_zero_safe():
    today = date(2026, 10, 22)
    phase = compute_cycle_phase(
        cycle_start_date=today,
        cycle_length=0,
        period_length=0,
        today=today,
    )
    assert phase in {"menstrual", "follicular", "ovulation", "luteal"}
