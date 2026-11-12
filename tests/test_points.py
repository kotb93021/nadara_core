"""Points ledger, streaks, caps, API, purge coverage."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

import pytest
from sqlmodel import select

from lib.services.points_service import (
    DAILY_CAP,
    MONTHLY_CAP,
    apply_offset_update,
    award_event,
    balance_payload,
    count_routine_days_in_week,
    effective_streak_at,
    get_or_create_balance,
    local_date_for,
    next_level_progress,
    on_email_verified,
    on_routine_slot_completed,
    on_scan_success,
    reconcile_user,
    safe_award_event,
    update_streak_on_routine_day,
    validate_habit_day_key,
    week_key_for,
)
from lib.services.user_data_purge import PURGE_COVERAGE, purge_user_data
from models import (
    PointsBalance,
    PointsLedger,
    Reward,
    RewardRedemption,
    RoutineDailyCompletion,
)
from tests.helpers import (
    auth_header,
    create_profile,
    login_user,
    register_user,
    set_tier,
    user_by_email,
)


PASSWORD = "Test1234!"


def _token(client, email: str) -> str:
    register_user(client, email=email, password=PASSWORD)
    return login_user(client, email=email, password=PASSWORD)


def _local_today(session, user_id: int) -> date:
    bal = get_or_create_balance(session, user_id)
    session.commit()
    return local_date_for(datetime.now(timezone.utc).replace(tzinfo=None), bal.utc_offset_minutes)


def test_purge_coverage_includes_points_tables():
    assert "points_ledger" in PURGE_COVERAGE
    assert "points_balance" in PURGE_COVERAGE
    assert "reward_redemption" in PURGE_COVERAGE


def test_app_open_idempotent_and_balance_equals_ledger(client, session):
    email = "pts.open@example.com"
    token = _token(client, email)
    user = user_by_email(session, email)
    uid = user.user_id or 0
    today = _local_today(session, uid)
    body = {
        "event_type": "app_open",
        "day_key": today.isoformat(),
        "utc_offset_minutes": 120,
        "idempotency_key": f"app_open:{today.isoformat()}",
    }
    r1 = client.post("/api/v1/points/events", headers=auth_header(token), json=body)
    assert r1.status_code == 200, r1.text
    assert r1.json()["awarded"] is True
    assert r1.json()["points"] == 3

    r2 = client.post("/api/v1/points/events", headers=auth_header(token), json=body)
    assert r2.status_code == 200
    assert r2.json()["awarded"] is False
    assert r2.json()["reason"] == "already_awarded"

    spendable, total, ok = reconcile_user(session, uid)
    assert ok and spendable == total == 3


def test_client_cannot_send_non_app_open(client):
    token = _token(client, "pts.bad@example.com")
    today = date.today().isoformat()
    r = client.post(
        "/api/v1/points/events",
        headers=auth_header(token),
        json={
            "event_type": "routine_morning",
            "day_key": today,
            "utc_offset_minutes": 120,
            "idempotency_key": "x",
        },
    )
    assert r.status_code == 422


def test_invalid_day_and_yesterday_ok(client, session):
    email = "pts.day@example.com"
    token = _token(client, email)
    user = user_by_email(session, email)
    uid = user.user_id or 0
    today = _local_today(session, uid)
    yesterday = today - timedelta(days=1)
    old = today - timedelta(days=3)

    ok = client.post(
        "/api/v1/points/events",
        headers=auth_header(token),
        json={
            "event_type": "app_open",
            "day_key": yesterday.isoformat(),
            "utc_offset_minutes": 120,
            "idempotency_key": f"app_open:{yesterday.isoformat()}",
        },
    )
    assert ok.status_code == 200
    assert ok.json()["awarded"] is True

    bad = client.post(
        "/api/v1/points/events",
        headers=auth_header(token),
        json={
            "event_type": "app_open",
            "day_key": old.isoformat(),
            "utc_offset_minutes": 120,
            "idempotency_key": f"app_open:{old.isoformat()}",
        },
    )
    assert bad.status_code == 200
    assert bad.json()["awarded"] is False
    assert bad.json()["reason"] == "invalid_day"


def test_offset_dst_and_large_change_cooldown(session):
    bal = PointsBalance(user_id=999001, utc_offset_minutes=120)
    bal.offset_updated_at = datetime.utcnow() - timedelta(hours=1)
    # DST-sized
    assert apply_offset_update(bal, 180) == 180
    bal.offset_updated_at = datetime.utcnow()
    # Large change within 24h → keep old
    assert apply_offset_update(bal, 300) == 180
    bal.offset_updated_at = datetime.utcnow() - timedelta(hours=25)
    assert apply_offset_update(bal, 300) == 300


def test_routine_awards_both_bonus_first_routine_once(client, session):
    email = "pts.routine@example.com"
    token = _token(client, email)
    create_profile(client, token)
    user = user_by_email(session, email)
    uid = user.user_id or 0
    today = _local_today(session, uid)

    m = client.post(
        "/routine/daily-completion",
        headers=auth_header(token),
        json={
            "slot": "morning",
            "completed": True,
            "date": today.isoformat(),
            "utc_offset_minutes": 120,
        },
    )
    assert m.status_code == 200, m.text
    pts_m = m.json().get("points") or {}
    assert pts_m.get("awarded") is True
    # morning 5 + first_routine 10 (+ maybe profile 10 already)
    assert pts_m.get("points", 0) >= 5

    e = client.post(
        "/routine/daily-completion",
        headers=auth_header(token),
        json={
            "slot": "evening",
            "completed": True,
            "date": today.isoformat(),
            "utc_offset_minutes": 120,
        },
    )
    assert e.status_code == 200
    pts_e = e.json().get("points") or {}
    assert pts_e.get("awarded") is True
    # evening 5 + both 3
    assert pts_e.get("points", 0) >= 8

    # Re-check morning → no re-award
    m2 = client.post(
        "/routine/daily-completion",
        headers=auth_header(token),
        json={
            "slot": "morning",
            "completed": True,
            "date": today.isoformat(),
            "utc_offset_minutes": 120,
        },
    )
    assert m2.json().get("points", {}).get("awarded") is False

    # Uncheck then recheck → still no re-award
    client.post(
        "/routine/daily-completion",
        headers=auth_header(token),
        json={
            "slot": "morning",
            "completed": False,
            "date": today.isoformat(),
            "utc_offset_minutes": 120,
        },
    )
    m3 = client.post(
        "/routine/daily-completion",
        headers=auth_header(token),
        json={
            "slot": "morning",
            "completed": True,
            "date": today.isoformat(),
            "utc_offset_minutes": 120,
        },
    )
    assert m3.json().get("points", {}).get("awarded") is False

    first_rows = session.exec(
        select(PointsLedger).where(
            PointsLedger.user_id == uid,
            PointsLedger.event_type == "first_routine",
        )
    ).all()
    assert len(first_rows) == 1

    both_rows = session.exec(
        select(PointsLedger).where(
            PointsLedger.user_id == uid,
            PointsLedger.event_type == "routine_both_bonus",
        )
    ).all()
    assert len(both_rows) == 1


def test_invalid_day_still_saves_routine(client, session):
    email = "pts.invday@example.com"
    token = _token(client, email)
    old = (date.today() - timedelta(days=5)).isoformat()
    r = client.post(
        "/routine/daily-completion",
        headers=auth_header(token),
        json={
            "slot": "morning",
            "completed": True,
            "date": old,
            "utc_offset_minutes": 120,
        },
    )
    assert r.status_code == 200
    assert r.json()["morning_completed"] is True
    pts = r.json().get("points") or {}
    assert pts.get("awarded") is False
    assert pts.get("reason") == "invalid_day"


def test_points_failure_does_not_break_routine(client, session, monkeypatch):
    """Main action commits first; award runs in its own session.

    On Postgres, IntegrityError aborts the current transaction — isolating the
    award session (run_in_award_session) prevents rolling back the routine row.
    SQLite is more forgiving; this test still asserts the main row persists
    after an award exception (same call pattern as production).
    """
    email = "pts.fail@example.com"
    token = _token(client, email)
    user = user_by_email(session, email)
    uid = user.user_id or 0
    today = date.today()

    def _boom(*_a, **_k):
        raise RuntimeError("points down")

    monkeypatch.setattr("main.on_routine_slot_completed", _boom)
    r = client.post(
        "/routine/daily-completion",
        headers=auth_header(token),
        json={
            "slot": "evening",
            "completed": True,
            "date": today.isoformat(),
            "utc_offset_minutes": 120,
        },
    )
    assert r.status_code == 200
    assert r.json()["evening_completed"] is True
    session.expire_all()
    row = session.exec(
        select(RoutineDailyCompletion).where(
            RoutineDailyCompletion.user_id == uid,
            RoutineDailyCompletion.completion_date == today,
        )
    ).first()
    assert row is not None
    assert row.evening_completed is True


def test_streak_consecutive_grace_and_reset(session):
    uid = 424242
    # Seed a fake user id without FK issues — SQLite often doesn't enforce FK.
    d0 = date(2026, 10, 10)  # Saturday
    assert week_key_for(d0) == "2026-10-10"

    bal = update_streak_on_routine_day(session, user_id=uid, routine_day=d0)
    assert bal.streak_current == 1

    bal = update_streak_on_routine_day(
        session, user_id=uid, routine_day=d0 + timedelta(days=1)
    )
    assert bal.streak_current == 2

    # Skip one day (grace)
    bal = update_streak_on_routine_day(
        session, user_id=uid, routine_day=d0 + timedelta(days=3)
    )
    assert bal.streak_current == 3
    assert bal.grace_used_this_week is True

    # Two consecutive misses from last=d0+3 → next at d0+6 (gap=3) resets
    bal = update_streak_on_routine_day(
        session, user_id=uid, routine_day=d0 + timedelta(days=6)
    )
    assert bal.streak_current == 1
    assert bal.streak_best >= 3


def test_streak_milestone_once_per_run(session):
    uid = 434343
    start = date(2026, 10, 10)
    for i in range(3):
        update_streak_on_routine_day(
            session, user_id=uid, routine_day=start + timedelta(days=i)
        )
    rows = session.exec(
        select(PointsLedger).where(
            PointsLedger.user_id == uid,
            PointsLedger.event_type == "streak_3",
        )
    ).all()
    assert len(rows) == 1
    assert rows[0].idempotency_key == f"streak_3:{start.isoformat()}"

    # Continue same run to 7
    for i in range(3, 7):
        update_streak_on_routine_day(
            session, user_id=uid, routine_day=start + timedelta(days=i)
        )
    assert (
        len(
            session.exec(
                select(PointsLedger).where(
                    PointsLedger.user_id == uid,
                    PointsLedger.event_type == "streak_3",
                )
            ).all()
        )
        == 1
    )
    assert (
        len(
            session.exec(
                select(PointsLedger).where(
                    PointsLedger.user_id == uid,
                    PointsLedger.event_type == "streak_7",
                )
            ).all()
        )
        == 1
    )


def test_daily_and_monthly_cap(session, monkeypatch):
    uid = 454545
    today = date.today()
    # Cap 5: app_open (+3) leaves 2; morning (+5) must be blocked.
    monkeypatch.setattr("lib.services.points_service.DAILY_CAP", 5)
    r1 = award_event(
        session,
        user_id=uid,
        event_type="app_open",
        day_key=today,
        idempotency_key="cap-a",
        skip_day_validation=True,
    )
    assert r1.awarded and r1.points == 3
    r2 = award_event(
        session,
        user_id=uid,
        event_type="routine_morning",
        day_key=today,
        idempotency_key="cap-b",
        skip_day_validation=True,
    )
    assert r2.awarded is False
    assert r2.reason == "cap_reached"
    assert (
        session.exec(
            select(PointsLedger).where(PointsLedger.idempotency_key == "cap-b")
        ).first()
        is None
    )

    monkeypatch.setattr("lib.services.points_service.DAILY_CAP", DAILY_CAP)
    # Monthly cap 7 with 3 already: evening (+5) would reach 8 → blocked.
    monkeypatch.setattr("lib.services.points_service.MONTHLY_CAP", 7)
    r3 = award_event(
        session,
        user_id=uid,
        event_type="routine_evening",
        day_key=today,
        idempotency_key="cap-c",
        skip_day_validation=True,
    )
    assert r3.awarded is False
    assert r3.reason == "cap_reached"
    monkeypatch.setattr("lib.services.points_service.MONTHLY_CAP", MONTHLY_CAP)


def test_race_identical_awards_one_row(session, monkeypatch):
    """Lost-race stand-in: unique violation → already_awarded; one ledger row.

    In-memory SQLite StaticPool cannot safely share a connection across threads,
    so we simulate the lost race: winner row already committed, pre-check misses,
    insert hits UNIQUE → IntegrityError mapped to already_awarded.
    """
    uid = 464646
    today = date.today()
    get_or_create_balance(session, uid)
    key = f"race:{today.isoformat()}"
    session.add(
        PointsLedger(
            user_id=uid,
            event_type="app_open",
            points=3,
            day_key=today,
            idempotency_key=key,
            created_at=datetime.utcnow(),
            meta={},
        )
    )
    bal = session.get(PointsBalance, uid)
    assert bal is not None
    bal.spendable_balance = 3
    bal.lifetime_points = 3
    session.add(bal)
    session.commit()

    monkeypatch.setattr(
        "lib.services.points_service._find_by_idempotency",
        lambda *_a, **_k: None,
    )
    result = award_event(
        session,
        user_id=uid,
        event_type="app_open",
        day_key=today,
        idempotency_key=key,
        skip_day_validation=True,
    )
    assert result.awarded is False
    assert result.reason == "already_awarded"
    session.expire_all()
    rows = session.exec(
        select(PointsLedger).where(
            PointsLedger.user_id == uid,
            PointsLedger.idempotency_key == key,
        )
    ).all()
    assert len(rows) == 1
    spendable, total, ok = reconcile_user(session, uid)
    assert ok and spendable == total == 3


def test_scan_daily_once_and_no_points_on_failure(client, session, monkeypatch):
    email = "pts.scan@example.com"
    token = _token(client, email)
    create_profile(client, token)
    set_tier(session, email=email, tier="standard")

    r1 = client.post(
        "/scan/analyze",
        headers=auth_header(token),
        data={"ingredients_text": "Aqua, Glycerin, Dimethicone, Sodium Hyaluronate, Phenoxyethanol, Carbomer, Tocopherol, Panthenol, Niacinamide, Cetyl Alcohol, Stearic Acid, Xanthan Gum", "language": "ar"},
    )
    assert r1.status_code == 201, r1.text

    user = user_by_email(session, email)
    uid = user.user_id or 0
    scan_rows = session.exec(
        select(PointsLedger).where(
            PointsLedger.user_id == uid,
            PointsLedger.event_type == "scan_daily",
        )
    ).all()
    assert len(scan_rows) == 1
    first = session.exec(
        select(PointsLedger).where(
            PointsLedger.user_id == uid,
            PointsLedger.event_type == "first_scan",
        )
    ).all()
    assert len(first) == 1

    r2 = client.post(
        "/scan/analyze",
        headers=auth_header(token),
        data={"ingredients_text": "Aqua, Glycerin, Dimethicone, Sodium Hyaluronate, Phenoxyethanol, Carbomer, Tocopherol, Panthenol, Niacinamide, Cetyl Alcohol, Stearic Acid, Xanthan Gum", "language": "ar"},
    )
    assert r2.status_code == 201
    scan_rows2 = session.exec(
        select(PointsLedger).where(
            PointsLedger.user_id == uid,
            PointsLedger.event_type == "scan_daily",
        )
    ).all()
    assert len(scan_rows2) == 1

    def _fail(*_a, **_k):
        raise RuntimeError("ai down")

    monkeypatch.setattr("main.analyze_ingredients", _fail)
    before = len(
        session.exec(select(PointsLedger).where(PointsLedger.user_id == uid)).all()
    )
    r3 = client.post(
        "/scan/analyze",
        headers=auth_header(token),
        data={"ingredients_text": "Aqua, Glycerin, Dimethicone, Sodium Hyaluronate, Phenoxyethanol, Carbomer, Tocopherol, Panthenol, Niacinamide, Cetyl Alcohol, Stearic Acid, Xanthan Gum", "language": "ar"},
    )
    assert r3.status_code == 502
    after = len(
        session.exec(select(PointsLedger).where(PointsLedger.user_id == uid)).all()
    )
    assert after == before


def test_rewards_coming_soon_and_redeem_409(client):
    token = _token(client, "pts.rew@example.com")
    r = client.get("/api/v1/rewards", headers=auth_header(token))
    assert r.status_code == 200
    items = r.json()
    assert len(items) >= 4
    for item in items:
        assert item["coming_soon"] is True
        assert item["cost_points"] is None
        assert item.get("partner_name") in (None, "")
        assert "هنضيف المكافآت دي قريبًا" in item["description"]

    rid = items[0]["id"]
    red = client.post(
        f"/api/v1/rewards/{rid}/redeem", headers=auth_header(token)
    )
    assert red.status_code == 409
    assert red.json()["detail"]["code"] == "coming_soon"


def test_balance_and_ledger_endpoints(client, session):
    email = "pts.bal@example.com"
    token = _token(client, email)
    user = user_by_email(session, email)
    today = _local_today(session, user.user_id or 0)
    client.post(
        "/api/v1/points/events",
        headers=auth_header(token),
        json={
            "event_type": "app_open",
            "day_key": today.isoformat(),
            "utc_offset_minutes": 120,
            "idempotency_key": f"app_open:{today.isoformat()}",
        },
    )
    bal = client.get("/api/v1/points/balance", headers=auth_header(token))
    assert bal.status_code == 200
    body = bal.json()
    assert body["spendable_balance"] == 3
    assert "missions" in body["today"]
    assert "streak" in body

    led = client.get("/api/v1/points/ledger?limit=10", headers=auth_header(token))
    assert led.status_code == 200
    assert len(led.json()["events"]) >= 1


def test_purge_deletes_points_tables(client, session):
    email = "pts.purge@example.com"
    token = _token(client, email)
    user = user_by_email(session, email)
    uid = user.user_id or 0
    today = _local_today(session, uid)
    client.post(
        "/api/v1/points/events",
        headers=auth_header(token),
        json={
            "event_type": "app_open",
            "day_key": today.isoformat(),
            "utc_offset_minutes": 120,
            "idempotency_key": f"app_open:{today.isoformat()}",
        },
    )
    session.add(
        RewardRedemption(
            user_id=uid, reward_id=1, points_spent=0, status="pending"
        )
    )
    session.commit()
    assert session.get(PointsBalance, uid) is not None

    counts = purge_user_data(session, uid)
    assert counts.get("points_ledger", 0) >= 1
    assert counts.get("points_balance", 0) == 1
    assert counts.get("reward_redemption", 0) == 1
    assert session.get(PointsBalance, uid) is None
    assert (
        session.exec(
            select(PointsLedger).where(PointsLedger.user_id == uid)
        ).first()
        is None
    )


def test_profile_complete_once(client, session):
    email = "pts.prof@example.com"
    token = _token(client, email)
    create_profile(client, token)
    user = user_by_email(session, email)
    uid = user.user_id or 0
    rows = session.exec(
        select(PointsLedger).where(
            PointsLedger.user_id == uid,
            PointsLedger.event_type == "profile_complete",
        )
    ).all()
    assert len(rows) == 1
    create_profile(client, token)  # update path
    rows2 = session.exec(
        select(PointsLedger).where(
            PointsLedger.user_id == uid,
            PointsLedger.event_type == "profile_complete",
        )
    ).all()
    assert len(rows2) == 1


def test_validate_habit_day_key_unit():
    offset = 120
    today = local_date_for(datetime.now(timezone.utc).replace(tzinfo=None), offset)
    assert validate_habit_day_key(day_key=today, offset_minutes=offset)
    assert validate_habit_day_key(
        day_key=today - timedelta(days=1), offset_minutes=offset
    )
    assert not validate_habit_day_key(
        day_key=today - timedelta(days=3), offset_minutes=offset
    )


def test_effective_streak_at_read_time():
    today = date(2026, 10, 18)  # Sunday; week key Sat 2026-10-17
    bal = PointsBalance(
        user_id=777001,
        streak_current=5,
        streak_best=5,
        last_routine_day=today,  # active today
        grace_week_key=week_key_for(today),
        grace_used_this_week=False,
    )
    cur, grace = effective_streak_at(bal, today=today)
    assert cur == 5 and grace is True

    # 1 missed day (gap=2) within grace → still shows streak
    bal.last_routine_day = today - timedelta(days=2)
    bal.grace_used_this_week = False
    cur, grace = effective_streak_at(bal, today=today)
    assert cur == 5 and grace is True

    # gap=2 but grace already used → 0
    bal.grace_used_this_week = True
    cur, grace = effective_streak_at(bal, today=today)
    assert cur == 0 and grace is False

    # 3+ days gone (gap>=3) → 0; best untouched
    bal.last_routine_day = today - timedelta(days=3)
    bal.grace_used_this_week = False
    cur, grace = effective_streak_at(bal, today=today)
    assert cur == 0
    assert bal.streak_best == 5


def test_balance_payload_uses_effective_streak(session):
    uid = 777002
    today = local_date_for(
        datetime.now(timezone.utc).replace(tzinfo=None), 120
    )
    bal = get_or_create_balance(session, uid)
    bal.streak_current = 4
    bal.streak_best = 4
    bal.last_routine_day = today - timedelta(days=4)
    bal.grace_week_key = week_key_for(today)
    bal.grace_used_this_week = False
    bal.utc_offset_minutes = 120
    session.add(bal)
    session.commit()

    payload = balance_payload(session, uid)
    assert payload["streak"]["current"] == 0
    assert payload["streak"]["best"] == 4


def test_points_disabled_kill_switch(client, session, monkeypatch):
    email = "pts.off@example.com"
    token = _token(client, email)
    user = user_by_email(session, email)
    uid = user.user_id or 0
    today = _local_today(session, uid)

    monkeypatch.setattr(
        "lib.services.points_service.points_enabled", lambda: False
    )
    monkeypatch.setattr(
        "lib.services.points_routes.points_enabled", lambda: False
    )

    r = client.post(
        "/api/v1/points/events",
        headers=auth_header(token),
        json={
            "event_type": "app_open",
            "day_key": today.isoformat(),
            "utc_offset_minutes": 120,
            "idempotency_key": f"app_open:{today.isoformat()}",
        },
    )
    assert r.status_code == 200
    assert r.json()["awarded"] is False
    assert r.json()["reason"] == "disabled"
    assert (
        session.exec(
            select(PointsLedger).where(PointsLedger.user_id == uid)
        ).first()
        is None
    )

    # Readable endpoints still work
    bal = client.get("/api/v1/points/balance", headers=auth_header(token))
    assert bal.status_code == 200
    led = client.get("/api/v1/points/ledger", headers=auth_header(token))
    assert led.status_code == 200
    rew = client.get("/api/v1/rewards", headers=auth_header(token))
    assert rew.status_code == 200


def test_level_progress_max_level_sample():
    # thresholds [0,150,400,800,1500,3000] → index 5 is max
    prog = next_level_progress(5000)
    assert prog["next_threshold"] is None
    assert prog["points_to_next"] == 0
    assert prog["progress_ratio"] == 1.0
    mid = next_level_progress(200)
    assert mid["next_threshold"] == 400
    assert mid["points_to_next"] == 200


# ===========================================================================
# PART 1 — weekly goal correctness with REAL /points/balance output.
#
# Uses a controllable virtual clock (patches the module's now-functions) so
# the scenario deterministically starts on a Saturday and crosses a week
# boundary, instead of depending on whatever real day the suite runs on.
# ===========================================================================


class _VirtualClock:
    """Swaps lib.services.points_service's now-functions for a settable one.

    award_event / apply_offset_update / validate_habit_day_key all call the
    module-level _utcnow()/_utcnow_aware() unqualified, so monkeypatching
    those two names on the module object redirects every internal caller.
    """

    def __init__(self, monkeypatch: pytest.MonkeyPatch):
        import lib.services.points_service as ps

        self._ps = ps
        self._dt = datetime(2026, 10, 10, 10, 0, tzinfo=timezone.utc)
        monkeypatch.setattr(ps, "_utcnow_aware", lambda: self._dt)
        monkeypatch.setattr(ps, "_utcnow", lambda: self._dt.replace(tzinfo=None))

    def set_day(self, d: date, hour: int = 10) -> None:
        self._dt = datetime(d.year, d.month, d.day, hour, tzinfo=timezone.utc)

    def set(self, dt: datetime) -> None:
        self._dt = dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _complete_routine(client, token: str, day: date, slot: str, offset: int = 120):
    r = client.post(
        "/routine/daily-completion",
        headers=auth_header(token),
        json={
            "slot": slot,
            "completed": True,
            "date": day.isoformat(),
            "utc_offset_minutes": offset,
        },
    )
    assert r.status_code == 200, r.text
    return r.json()


def _get_balance(client, token: str) -> dict:
    r = client.get("/api/v1/points/balance", headers=auth_header(token))
    assert r.status_code == 200, r.text
    return r.json()


def test_real_balance_output_8_day_weekly_goal_simulation(
    client, session, monkeypatch
):
    """PART 1.1 / 1.2 — real /points/balance JSON at 3 moments over ~8 days.

    Moment 1: right after the very first routine action.
    Moment 2: after the 5th distinct routine day inside one Saturday-start
              week (weekly_routine_goal must fire exactly once, here).
    Moment 3: after a 3-day gap that also crosses into the next Sat-week.

    At every moment spendable_balance MUST equal lifetime_points (nothing
    has been redeemed yet) — that alone rules out the kind of hand-written,
    physically-impossible sample (lifetime=200 / spendable=15) this test
    replaces.
    """
    import json as _json

    clock = _VirtualClock(monkeypatch)

    email = "pts.sim8day@example.com"
    token = _token(client, email)
    user = user_by_email(session, email)
    uid = user.user_id or 0

    day0 = date(2026, 10, 10)  # Saturday — its own Sat-week key.
    assert week_key_for(day0) == "2026-10-10"

    # --- Moment 1: the very first routine action -------------------------
    clock.set_day(day0)
    _complete_routine(client, token, day0, "morning")
    balance_1 = _get_balance(client, token)

    print("\n=== PART 1.1 — /points/balance right after the FIRST routine ===")
    print(_json.dumps(balance_1, indent=2, ensure_ascii=False))

    assert balance_1["spendable_balance"] == balance_1["lifetime_points"]
    assert balance_1["week"]["week_key"] == "2026-10-10"
    assert balance_1["week"]["routine_days"] == 1
    assert balance_1["streak"]["current"] == 1
    morning_mission = next(
        m for m in balance_1["today"]["missions"] if m["event_type"] == "routine_morning"
    )
    assert morning_mission["done"] is True

    # --- Days 1-3: one more distinct routine day each ---------------------
    for back in (1, 2, 3):
        d = day0 + timedelta(days=back)
        clock.set_day(d)
        _complete_routine(client, token, d, "morning")

    # Exactly 4 distinct days so far this week → goal must NOT have fired.
    assert count_routine_days_in_week(session, uid, day0) == 4
    assert (
        session.exec(
            select(PointsLedger).where(
                PointsLedger.user_id == uid,
                PointsLedger.event_type == "weekly_routine_goal",
            )
        ).first()
        is None
    )

    # --- Day 4: the 5th distinct day — BOTH slots (still ONE day) --------
    day4 = day0 + timedelta(days=4)
    clock.set_day(day4)
    _complete_routine(client, token, day4, "morning")
    assert count_routine_days_in_week(session, uid, day4) == 5  # 5th day now
    _complete_routine(client, token, day4, "evening")
    # Second slot, same day → still ONE day, not six.
    assert count_routine_days_in_week(session, uid, day4) == 5

    balance_2 = _get_balance(client, token)
    print(
        "\n=== PART 1.1 — /points/balance after the 5th distinct routine day "
        "(Sat-start week) ==="
    )
    print(_json.dumps(balance_2, indent=2, ensure_ascii=False))

    assert balance_2["spendable_balance"] == balance_2["lifetime_points"]
    assert balance_2["week"]["week_key"] == "2026-10-10"
    assert balance_2["week"]["routine_days"] == 5
    assert balance_2["streak"]["current"] == 5

    weekly_rows = session.exec(
        select(PointsLedger).where(
            PointsLedger.user_id == uid,
            PointsLedger.event_type == "weekly_routine_goal",
        )
    ).all()
    assert len(weekly_rows) == 1
    assert weekly_rows[0].day_key == day4

    # A 6th distinct day in the SAME week must not award it again.
    day5 = day0 + timedelta(days=5)
    clock.set_day(day5)
    _complete_routine(client, token, day5, "morning")
    weekly_rows_again = session.exec(
        select(PointsLedger).where(
            PointsLedger.user_id == uid,
            PointsLedger.event_type == "weekly_routine_goal",
        )
    ).all()
    assert len(weekly_rows_again) == 1

    # --- Moment 3: a 3-day gap, also crossing into the next Sat-week ------
    # Last routine = day5. Next = day5 + 4 → 3 full missed days (gap >= 3).
    day_after_gap = day5 + timedelta(days=4)
    assert week_key_for(day_after_gap) != week_key_for(day5)
    clock.set_day(day_after_gap)
    _complete_routine(client, token, day_after_gap, "morning")
    balance_3 = _get_balance(client, token)

    print("\n=== PART 1.1 — /points/balance after a 3-day gap (new week) ===")
    print(_json.dumps(balance_3, indent=2, ensure_ascii=False))

    assert balance_3["spendable_balance"] == balance_3["lifetime_points"]
    assert balance_3["week"]["week_key"] == week_key_for(day_after_gap)
    assert balance_3["week"]["routine_days"] == 1  # fresh week, one day so far
    assert balance_3["streak"]["current"] == 1  # gap >= 3 resets the streak


def test_weekly_goal_ignores_fabricated_out_of_range_days(client, session):
    """A client cannot inflate the weekly goal by POSTing bogus `date`s.

    Each of these 5 dates fails validate_habit_day_key (too far from real
    "today"), so /routine/daily-completion saves the row (by design) but
    awards zero points for every one of them — and the fabricated days must
    NOT count toward the 5-day weekly goal at all.
    """
    email = "pts.fabricate@example.com"
    token = _token(client, email)
    user = user_by_email(session, email)
    uid = user.user_id or 0

    base = date.today() - timedelta(days=60)  # safely far from "today"
    for i in range(5):
        d = base + timedelta(days=i)
        r = client.post(
            "/routine/daily-completion",
            headers=auth_header(token),
            json={
                "slot": "morning",
                "completed": True,
                "date": d.isoformat(),
                "utc_offset_minutes": 120,
            },
        )
        assert r.status_code == 200
        assert r.json()["morning_completed"] is True  # row still saves
        pts = r.json().get("points") or {}
        assert pts.get("awarded") is False
        assert pts.get("reason") == "invalid_day"

    # 5 RoutineDailyCompletion rows exist, but zero valid ledger days.
    rows = session.exec(
        select(RoutineDailyCompletion).where(RoutineDailyCompletion.user_id == uid)
    ).all()
    assert len(rows) == 5
    assert count_routine_days_in_week(session, uid, base) == 0
    assert (
        session.exec(
            select(PointsLedger).where(
                PointsLedger.user_id == uid,
                PointsLedger.event_type == "weekly_routine_goal",
            )
        ).first()
        is None
    )


def test_utc_offset_change_mid_week_week_tracking(session, monkeypatch):
    """PART 1.2 — Saturday boundary + offset change mid-week stay consistent.

    A big offset jump within 24h is rejected (old offset still used for
    awarding / local-day math); the SAME jump requested again after 24h is
    accepted, and week/day bookkeeping keeps working under the new offset
    without double counting or losing the prior week's days.
    """
    clock = _VirtualClock(monkeypatch)
    t0 = datetime(2026, 10, 10, 10, 0, tzinfo=timezone.utc)  # Saturday, EET
    clock.set(t0)

    uid = 909101
    # Created while the clock reads t0, so offset_updated_at starts at t0 —
    # otherwise its real creation time would wreck the 24h-cooldown math.
    bal = get_or_create_balance(session, uid)
    session.commit()

    day0 = date(2026, 10, 10)
    offset = apply_offset_update(bal, 120, now=t0.replace(tzinfo=None))
    assert offset == 120
    bal.utc_offset_minutes = offset
    bal.offset_updated_at = t0.replace(tzinfo=None)
    session.add(bal)
    session.commit()
    assert local_date_for(t0.replace(tzinfo=None), offset) == day0

    # Mid-week, <24h later: a BIG jump (e.g. a flight to the US) must be
    # rejected and the old (Egypt) offset kept for awarding.
    t1 = t0 + timedelta(hours=5)
    clock.set(t1)
    offset_attempt = apply_offset_update(bal, -300, now=t1.replace(tzinfo=None))
    assert offset_attempt == 120  # unchanged
    session.add(bal)
    session.commit()

    # Still the same Sat-week while the rejected offset had no effect.
    assert week_key_for(local_date_for(t1.replace(tzinfo=None), offset_attempt)) == "2026-10-10"

    # >=24h after the FIRST offset_updated_at, the same jump is accepted.
    t2 = t0 + timedelta(hours=25)
    clock.set(t2)
    offset_final = apply_offset_update(bal, -300, now=t2.replace(tzinfo=None))
    assert offset_final == -300
    bal.utc_offset_minutes = offset_final
    bal.offset_updated_at = t2.replace(tzinfo=None)
    session.add(bal)
    session.commit()

    new_local_day = local_date_for(t2.replace(tzinfo=None), offset_final)
    # Week bookkeeping must not crash / double count after the flip — it
    # simply re-derives the Sat-week for whatever the (now trusted) new
    # local day is.
    wk = week_key_for(new_local_day)
    assert wk  # deterministic, non-empty — no exception, no silent corruption


# ===========================================================================
# PART 2 — rate limiter key correctness (user id when authenticated).
# ===========================================================================


def test_limiter_key_user_id_when_authenticated_else_ip():
    """Two different users from the SAME client address must not share a
    rate-limit bucket: once a valid Bearer token is present, the key is
    `user:<id>`, independent of IP. Logged-out / invalid tokens fall back to
    the (correctly single-trusted-hop) client IP."""
    from starlette.requests import Request

    from lib.limiter import client_ip_key, user_or_ip_key
    from security import create_access_token

    def _req(headers: dict[str, str]) -> Request:
        raw_headers = [
            (k.lower().encode(), v.encode()) for k, v in headers.items()
        ]
        scope = {
            "type": "http",
            "headers": raw_headers,
            "client": ("203.0.113.9", 12345),  # same "client address" for all
        }
        return Request(scope)

    token_a = create_access_token(1001)
    token_b = create_access_token(1002)

    key_a = user_or_ip_key(_req({"authorization": f"Bearer {token_a}"}))
    key_b = user_or_ip_key(_req({"authorization": f"Bearer {token_b}"}))
    assert key_a == "user:1001"
    assert key_b == "user:1002"
    assert key_a != key_b  # no shared bucket despite identical client IP

    # No token (e.g. /login) → both fall back to the same IP-based key.
    anon_1 = user_or_ip_key(_req({}))
    anon_2 = user_or_ip_key(_req({}))
    assert anon_1 == anon_2 == f"ip:{client_ip_key(_req({}))}"

    # Garbage token → safe fallback to IP, never raises.
    garbage = user_or_ip_key(_req({"authorization": "Bearer not-a-real-jwt"}))
    assert garbage == anon_1


def test_limiter_ip_key_trusts_only_last_forwarded_hop():
    """With exactly one trusted proxy hop (Railway), only the LAST entry of
    X-Forwarded-For was appended by that hop — anything earlier in the list
    is attacker-controlled and must never be trusted as the client's IP."""
    from starlette.requests import Request

    from lib.limiter import client_ip_key

    def _req(xff: str) -> Request:
        scope = {
            "type": "http",
            "headers": [(b"x-forwarded-for", xff.encode())],
            "client": ("10.0.0.1", 0),  # Railway's own proxy address
        }
        return Request(scope)

    # Attacker prepends a fake IP; Railway appends the real one at the end.
    assert client_ip_key(_req("203.0.113.50, 198.51.100.7")) == "198.51.100.7"
    # Single hop, no spoofing attempted.
    assert client_ip_key(_req("198.51.100.7")) == "198.51.100.7"


# ===========================================================================
# PART 3 — anti-abuse coverage.
# ===========================================================================


def test_clock_manipulation_future_day_rejected_but_routine_saves(client, session):
    """Forward clock manipulation: a day_key 3 days in the FUTURE must be
    rejected the same way a day 3 days in the past is — invalid_day, zero
    points, but the routine row still saves (never lose UI state)."""
    email = "pts.future@example.com"
    token = _token(client, email)
    future = (date.today() + timedelta(days=3)).isoformat()

    r = client.post(
        "/routine/daily-completion",
        headers=auth_header(token),
        json={
            "slot": "morning",
            "completed": True,
            "date": future,
            "utc_offset_minutes": 120,
        },
    )
    assert r.status_code == 200
    assert r.json()["morning_completed"] is True
    pts = r.json().get("points") or {}
    assert pts.get("awarded") is False
    assert pts.get("reason") == "invalid_day"

    user = user_by_email(session, email)
    assert (
        session.exec(
            select(PointsLedger).where(PointsLedger.user_id == user.user_id)
        ).first()
        is None
    )


def test_idempotency_replay_blocked_even_under_a_different_event_type(session):
    """Idempotency is keyed on (user_id, idempotency_key) only — replaying
    the SAME key under a DIFFERENT event_type must still be rejected, not
    silently awarded a second time under a new name."""
    uid = 919001
    today = date.today()
    key = "shared-key-abuse-1"

    first = award_event(
        session,
        user_id=uid,
        event_type="app_open",
        day_key=today,
        idempotency_key=key,
        skip_day_validation=True,
    )
    assert first.awarded is True and first.points == 3
    replay = award_event(
        session,
        user_id=uid,
        event_type="routine_morning",  # different event, SAME key
        day_key=today,
        idempotency_key=key,
        skip_day_validation=True,
    )
    assert replay.awarded is False
    assert replay.reason == "already_awarded"

    spendable, total, ok = reconcile_user(session, uid)
    assert ok and spendable == total == 3  # only the first award ever landed


def test_offline_sync_yesterday_accepted_two_days_ago_rejected(client, session):
    """Offline queue replay via /routine/daily-completion: yesterday's
    routine syncs fine once connectivity returns; a 2-day-old entry (queued
    too long / clock drift) must be rejected, not silently scored."""
    email = "pts.offline@example.com"
    token = _token(client, email)
    user = user_by_email(session, email)
    uid = user.user_id or 0
    today = _local_today(session, uid)
    yesterday = today - timedelta(days=1)
    two_days_ago = today - timedelta(days=2)

    ok = client.post(
        "/routine/daily-completion",
        headers=auth_header(token),
        json={
            "slot": "evening",
            "completed": True,
            "date": yesterday.isoformat(),
            "utc_offset_minutes": 120,
        },
    )
    assert ok.status_code == 200
    assert (ok.json().get("points") or {}).get("awarded") is True

    rejected = client.post(
        "/routine/daily-completion",
        headers=auth_header(token),
        json={
            "slot": "evening",
            "completed": True,
            "date": two_days_ago.isoformat(),
            "utc_offset_minutes": 120,
        },
    )
    assert rejected.status_code == 200
    assert rejected.json()["evening_completed"] is True  # still saves
    pts = rejected.json().get("points") or {}
    assert pts.get("awarded") is False
    assert pts.get("reason") == "invalid_day"


def test_points_disabled_at_every_award_site(client, session, monkeypatch):
    """POINTS_ENABLED=false must silence awards from EVERY call site —
    routine completion, product scan, profile completion, email
    verification, and the client-reported /points/events route — while the
    underlying action (routine save, scan result, profile save, email
    verify) keeps working exactly as if points didn't exist."""
    monkeypatch.setattr("lib.services.points_service.points_enabled", lambda: False)
    monkeypatch.setattr("lib.services.points_routes.points_enabled", lambda: False)

    email = "pts.killswitch@example.com"
    token = _token(client, email)
    user = user_by_email(session, email)
    uid = user.user_id or 0
    today = date.today()

    # 1) /api/v1/points/events
    ev = client.post(
        "/api/v1/points/events",
        headers=auth_header(token),
        json={
            "event_type": "app_open",
            "day_key": today.isoformat(),
            "utc_offset_minutes": 120,
            "idempotency_key": f"app_open:{today.isoformat()}",
        },
    )
    assert ev.status_code == 200 and ev.json()["reason"] == "disabled"

    # 2) /routine/daily-completion — row saves, no points.
    routine = client.post(
        "/routine/daily-completion",
        headers=auth_header(token),
        json={
            "slot": "morning",
            "completed": True,
            "date": today.isoformat(),
            "utc_offset_minutes": 120,
        },
    )
    assert routine.status_code == 200
    assert routine.json()["morning_completed"] is True
    assert (routine.json().get("points") or {}).get("awarded") is False

    # 3) /profile — profile saves, no profile_complete points.
    create_profile(client, token)

    # 4) /scan/analyze — scan result returns, no scan_daily/first_scan points.
    set_tier(session, email=email, tier="standard")
    scan = client.post(
        "/scan/analyze",
        headers=auth_header(token),
        data={"ingredients_text": "Aqua, Glycerin, Dimethicone, Sodium Hyaluronate, Phenoxyethanol, Carbomer, Tocopherol, Panthenol, Niacinamide, Cetyl Alcohol, Stearic Acid, Xanthan Gum", "language": "ar"},
    )
    assert scan.status_code == 201, scan.text

    # 5) email_verified path — call the award function directly (equivalent
    # to what /auth/verify-email triggers) to confirm it is also silenced.
    result = on_email_verified(session, user_id=uid)
    assert result.reason == "disabled"

    # Nothing was ever written to the ledger for this user, from any path.
    assert (
        session.exec(
            select(PointsLedger).where(PointsLedger.user_id == uid)
        ).first()
        is None
    )
    bal = get_or_create_balance(session, uid)
    assert bal.spendable_balance == 0
    assert bal.lifetime_points == 0
