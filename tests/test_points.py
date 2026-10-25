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
    effective_streak_at,
    get_or_create_balance,
    local_date_for,
    next_level_progress,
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
    assert r1.json()["points"] == 5

    r2 = client.post("/api/v1/points/events", headers=auth_header(token), json=body)
    assert r2.status_code == 200
    assert r2.json()["awarded"] is False
    assert r2.json()["reason"] == "already_awarded"

    spendable, total, ok = reconcile_user(session, uid)
    assert ok and spendable == total == 5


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
    # morning 10 + first_routine 20 (+ maybe profile 20 already)
    assert pts_m.get("points", 0) >= 10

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
    # evening 10 + both 5
    assert pts_e.get("points", 0) >= 15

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
    monkeypatch.setattr("lib.services.points_service.DAILY_CAP", 10)
    # Award 5 then 5 then blocked
    r1 = award_event(
        session,
        user_id=uid,
        event_type="app_open",
        day_key=today,
        idempotency_key="cap-a",
        skip_day_validation=True,
    )
    assert r1.awarded and r1.points == 5
    # Use routine_morning (+10) — would exceed cap 10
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
    monkeypatch.setattr("lib.services.points_service.MONTHLY_CAP", 8)
    # Monthly: already have 5 from app_open; another daily should hit monthly
    r3 = award_event(
        session,
        user_id=uid,
        event_type="routine_evening",
        day_key=today,
        idempotency_key="cap-c",
        skip_day_validation=True,
    )
    # evening is 10, monthly cap 8 with 5 already → blocked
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
            points=5,
            day_key=today,
            idempotency_key=key,
            created_at=datetime.utcnow(),
            meta={},
        )
    )
    bal = session.get(PointsBalance, uid)
    assert bal is not None
    bal.spendable_balance = 5
    bal.lifetime_points = 5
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
    assert ok and spendable == total == 5


def test_scan_daily_once_and_no_points_on_failure(client, session, monkeypatch):
    email = "pts.scan@example.com"
    token = _token(client, email)
    create_profile(client, token)
    set_tier(session, email=email, tier="standard")

    r1 = client.post(
        "/scan/analyze",
        headers=auth_header(token),
        data={"ingredients_text": "Aqua, Glycerin", "language": "ar"},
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
        data={"ingredients_text": "Aqua, Niacinamide", "language": "ar"},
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
        data={"ingredients_text": "Aqua, FAIL", "language": "ar"},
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
    assert body["spendable_balance"] == 5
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
