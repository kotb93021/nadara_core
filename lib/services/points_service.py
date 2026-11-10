"""Server-authoritative points ledger, streaks, and caps.

Live routes call ``safe_*`` helpers so a points failure never breaks the
primary action. Legacy UserProgress / CoinTransaction are frozen — do not write.
"""

from __future__ import annotations

import logging
import os
import re
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from typing import Any, Optional

from sqlalchemy import func, text
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from lib.services.tier_gate import effective_tier
from models import (
    PointsBalance,
    PointsLedger,
    PointsRule,
    User,
)

logger = logging.getLogger(__name__)

# --- Config (also mirrored in points_rule.meta / seed) ---
DAILY_CAP = 60
MONTHLY_CAP = 1500
LEVEL_THRESHOLDS = [0, 150, 400, 800, 1500, 3000]  # unchanged (PROMPT 41C)
STREAK_MILESTONES = (3, 7, 14, 30)


def half_points(value: int) -> int:
    """PROMPT 41C — ceil(n/2); never round a positive award to 0."""
    n = int(value)
    if n <= 0:
        return 0
    return (n + 1) // 2


# Halved from prior baseline (10→5, 20→10, 5→3, 3→2, …).
STREAK_MILESTONE_POINTS = {
    3: half_points(10),
    7: half_points(25),
    14: half_points(50),
    30: half_points(100),
}
WEEK_START_WEEKDAY = 5  # Saturday (Python Mon=0 … Sun=6)
DEFAULT_UTC_OFFSET_MINUTES = 120  # Egypt EET
CLIENT_REPORTABLE_EVENTS = frozenset({"app_open"})
DAILY_EVENT_TYPES = frozenset(
    {
        "app_open",
        "routine_morning",
        "routine_evening",
        "routine_both_bonus",
        "scan_daily",
        "comfort_checkin",
    }
)
ONCE_EVENT_TYPES = frozenset(
    {
        "first_scan",
        "profile_complete",
        "email_verified",
        "first_routine",
        "notifications_on",
        "streak_3",
        "streak_7",
        "streak_14",
        "streak_30",
    }
)
HABIT_DAY_EVENTS = frozenset(
    {
        "app_open",
        "routine_morning",
        "routine_evening",
        "routine_both_bonus",
        "first_routine",
        "weekly_routine_goal",
        "streak_3",
        "streak_7",
        "streak_14",
        "streak_30",
        "comfort_checkin",
        "notifications_on",
        "profile_complete",
        "email_verified",
    }
)
AI_DAY_EVENTS = frozenset({"scan_daily", "first_scan"})

REWARDS_REDEMPTION_ENABLED = (
    os.getenv("REWARDS_REDEMPTION_ENABLED", "false").strip().lower()
    in {"1", "true", "yes", "on"}
)


def _env_flag(name: str, default: str = "true") -> bool:
    return os.getenv(name, default).strip().lower() in {"1", "true", "yes", "on"}


def points_enabled() -> bool:
    """Kill switch — when false, no awards; balance/ledger/rewards stay readable."""
    return _env_flag("POINTS_ENABLED", "true")


def run_in_award_session(fn, /, **kwargs):
    """Run an award helper in its own DB session + transaction.

    Call sites must commit the main action first, then call this. On Postgres,
    an IntegrityError aborts the current transaction; isolating awards in a
    fresh session ensures rollback cannot undo the main row. SQLite is more
    forgiving but we use the same pattern everywhere.
    """
    from database import engine

    with Session(engine) as award_session:
        try:
            return fn(award_session, **kwargs)
        except Exception:
            try:
                award_session.rollback()
            except Exception:
                pass
            raise

SEED_RULES: list[dict[str, Any]] = [
    # PROMPT 41C — all awards halved (ceil); levels/reward prices unchanged.
    {"event_type": "app_open", "points": half_points(5), "cadence": "daily", "active": True},
    {
        "event_type": "routine_morning",
        "points": half_points(10),
        "cadence": "daily",
        "active": True,
    },
    {
        "event_type": "routine_evening",
        "points": half_points(10),
        "cadence": "daily",
        "active": True,
    },
    {
        "event_type": "routine_both_bonus",
        "points": half_points(5),
        "cadence": "daily",
        "active": True,
    },
    {
        "event_type": "scan_daily",
        "points": half_points(3),
        "cadence": "daily",
        "active": True,
    },
    {
        "event_type": "first_scan",
        "points": half_points(20),
        "cadence": "once",
        "active": True,
    },
    {
        "event_type": "profile_complete",
        "points": half_points(20),
        "cadence": "once",
        "active": True,
    },
    {
        "event_type": "email_verified",
        "points": half_points(20),
        "cadence": "once",
        "active": True,
    },
    {
        "event_type": "first_routine",
        "points": half_points(20),
        "cadence": "once",
        "active": True,
    },
    {
        "event_type": "streak_3",
        "points": half_points(10),
        "cadence": "streak_milestone",
        "active": True,
    },
    {
        "event_type": "streak_7",
        "points": half_points(25),
        "cadence": "streak_milestone",
        "active": True,
    },
    {
        "event_type": "streak_14",
        "points": half_points(50),
        "cadence": "streak_milestone",
        "active": True,
    },
    {
        "event_type": "streak_30",
        "points": half_points(100),
        "cadence": "streak_milestone",
        "active": True,
    },
    {
        "event_type": "weekly_routine_goal",
        "points": half_points(30),
        "cadence": "weekly",
        "active": True,
    },
    {
        "event_type": "comfort_checkin",
        "points": half_points(3),
        "cadence": "daily",
        "active": False,
    },
    {
        "event_type": "notifications_on",
        "points": half_points(20),
        "cadence": "once",
        "active": False,
    },
]

SEED_REWARDS: list[dict[str, Any]] = [
    {
        "title": "كوبون خصم",
        "title_en": "Discount coupon",
        "description": "هنضيف المكافآت دي قريبًا",
        "description_en": "We'll add these rewards soon",
        "type": "coupon",
    },
    {
        "title": "هدية للعناية بالبشرة",
        "title_en": "Skincare gift",
        "description": "هنضيف المكافآت دي قريبًا",
        "description_en": "We'll add these rewards soon",
        "type": "product",
    },
    {
        "title": "كود خصم حصري",
        "title_en": "Exclusive promo code",
        "description": "هنضيف المكافآت دي قريبًا",
        "description_en": "We'll add these rewards soon",
        "type": "code",
    },
    {
        "title": "مفاجأة",
        "title_en": "Surprise",
        "description": "هنضيف المكافآت دي قريبًا",
        "description_en": "We'll add these rewards soon",
        "type": "coupon",
    },
]

# Fallback English when legacy rows lack title_en / description_en.
_REWARD_EN_BY_AR_TITLE: dict[str, tuple[str, str]] = {
    spec["title"]: (spec["title_en"], spec["description_en"]) for spec in SEED_REWARDS
}

_REWARD_CODE_BY_AR_TITLE: dict[str, str] = {
    "كوبون خصم": "discount_coupon",
    "هدية للعناية بالبشرة": "skincare_gift",
    "كود خصم حصري": "exclusive_promo_code",
    "مفاجأة": "surprise",
}

_REWARD_CODE_BY_TYPE: dict[str, str] = {
    "coupon": "discount_coupon",
    "product": "skincare_gift",
    "code": "exclusive_promo_code",
}

_ARABIC_SCRIPT = re.compile(r"[\u0600-\u06FF]")


def reward_code_for(row: Any) -> str:
    """Stable catalog code — clients should localize from this, not display text."""
    title = (getattr(row, "title", None) or "").strip()
    if title in _REWARD_CODE_BY_AR_TITLE:
        return _REWARD_CODE_BY_AR_TITLE[title]
    rtype = (getattr(row, "type", None) or "coupon").strip().lower()
    return _REWARD_CODE_BY_TYPE.get(rtype, "discount_coupon")


def localized_reward_fields(row: Any, language: str) -> tuple[str, str]:
    """Pick Arabic or English reward title/description for the request language.

    English responses must never contain Arabic-script display text. Prefer
    title_en / description_en, then seed map by Arabic title, then type map.
    """
    lang = (language or "en").lower()
    title = getattr(row, "title", "") or ""
    description = getattr(row, "description", "") or ""
    if lang.startswith("ar"):
        return title, description
    title_en = (getattr(row, "title_en", None) or "").strip()
    desc_en = (getattr(row, "description_en", None) or "").strip()
    if not title_en or not desc_en:
        mapped = _REWARD_EN_BY_AR_TITLE.get(title)
        if mapped:
            title_en = title_en or mapped[0]
            desc_en = desc_en or mapped[1]
    if not title_en or _ARABIC_SCRIPT.search(title_en):
        # Last resort by type so EN never leaks Arabic titles.
        code = reward_code_for(row)
        title_en = {
            "discount_coupon": "Discount coupon",
            "skincare_gift": "Skincare gift",
            "exclusive_promo_code": "Exclusive promo code",
            "surprise": "Surprise",
        }.get(code, "Reward")
    if not desc_en or _ARABIC_SCRIPT.search(desc_en):
        desc_en = "We'll add these rewards soon"
    return title_en, desc_en


@dataclass
class AwardResult:
    awarded: bool = False
    points: int = 0
    reason: Optional[str] = None
    spendable_balance: int = 0
    lifetime_points: int = 0
    level: int = 0
    streak_current: int = 0
    event_type: Optional[str] = None


@dataclass
class AwardBatchResult:
    awarded: bool = False
    points: int = 0
    reason: Optional[str] = None
    spendable_balance: int = 0
    lifetime_points: int = 0
    level: int = 0
    streak_current: int = 0
    events: list[AwardResult] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {
            "awarded": self.awarded,
            "points": self.points,
            "reason": self.reason,
            "spendable_balance": self.spendable_balance,
            "lifetime_points": self.lifetime_points,
            "level": self.level,
            "streak_current": self.streak_current,
        }


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _utcnow_aware() -> datetime:
    return datetime.now(timezone.utc)


def week_key_for(d: date) -> str:
    """Saturday-start ISO week key = that Saturday's date."""
    days_since_sat = (d.weekday() - WEEK_START_WEEKDAY) % 7
    saturday = d - timedelta(days=days_since_sat)
    return saturday.isoformat()


def local_date_for(utc_now: datetime, offset_minutes: int) -> date:
    if utc_now.tzinfo is None:
        base = utc_now.replace(tzinfo=timezone.utc)
    else:
        base = utc_now
    return (base + timedelta(minutes=int(offset_minutes))).date()


def utc_date_for(utc_now: datetime) -> date:
    if utc_now.tzinfo is None:
        return utc_now.date()
    return utc_now.astimezone(timezone.utc).date()


def level_for_lifetime(lifetime: int) -> int:
    level = 0
    for i, threshold in enumerate(LEVEL_THRESHOLDS):
        if lifetime >= threshold:
            level = i
        else:
            break
    return level


def next_level_progress(lifetime: int) -> dict[str, Any]:
    level = level_for_lifetime(lifetime)
    current_threshold = LEVEL_THRESHOLDS[level]
    if level + 1 >= len(LEVEL_THRESHOLDS):
        return {
            "level": level,
            "current_threshold": current_threshold,
            "next_threshold": None,
            "points_into_level": lifetime - current_threshold,
            "points_to_next": 0,
            "progress_ratio": 1.0,
        }
    nxt = LEVEL_THRESHOLDS[level + 1]
    span = max(nxt - current_threshold, 1)
    into = lifetime - current_threshold
    return {
        "level": level,
        "current_threshold": current_threshold,
        "next_threshold": nxt,
        "points_into_level": into,
        "points_to_next": max(nxt - lifetime, 0),
        "progress_ratio": min(max(into / span, 0.0), 1.0),
    }


def get_or_create_balance(session: Session, user_id: int) -> PointsBalance:
    row = session.get(PointsBalance, user_id)
    if row is not None:
        return row
    row = PointsBalance(
        user_id=user_id,
        utc_offset_minutes=DEFAULT_UTC_OFFSET_MINUTES,
        offset_updated_at=_utcnow(),
        updated_at=_utcnow(),
    )
    try:
        with session.begin_nested():
            session.add(row)
            session.flush()
    except IntegrityError:
        row = session.get(PointsBalance, user_id)
        if row is None:
            raise
        return row
    return row


def seed_points_rules(session: Session) -> int:
    """Idempotent seed/update of points_rule rows. Returns rows inserted or updated.

    PROMPT 41C: existing rows get their ``points``/``active``/``cadence`` refreshed
    from SEED_RULES so award amounts stay server-authoritative. Ledger history is
    never rewritten.
    """
    touched = 0
    for spec in SEED_RULES:
        existing = session.exec(
            select(PointsRule).where(PointsRule.event_type == spec["event_type"])
        ).first()
        if existing is not None:
            changed = False
            new_points = int(spec["points"])
            new_cadence = spec["cadence"]
            new_active = bool(spec["active"])
            if int(existing.points or 0) != new_points:
                existing.points = new_points
                changed = True
            if (existing.cadence or "") != new_cadence:
                existing.cadence = new_cadence
                changed = True
            if bool(existing.active) != new_active:
                existing.active = new_active
                changed = True
            if changed:
                session.add(existing)
                touched += 1
            continue
        session.add(
            PointsRule(
                event_type=spec["event_type"],
                points=int(spec["points"]),
                cadence=spec["cadence"],
                active=bool(spec["active"]),
                tier_multiplier_free=1.0,
                tier_multiplier_standard=1.0,
                tier_multiplier_vip=1.0,
                meta={},
            )
        )
        touched += 1
    if touched:
        session.commit()
    return touched


def backfill_reward_english(session: Session) -> int:
    """Fill empty title_en/description_en on existing rows by stable Arabic title.

    Never overwrites non-empty English values (ops edits stay). Matching key is
    the Arabic ``title`` from SEED_REWARDS (production placeholders).
    """
    from models import Reward

    updated = 0
    rows = session.exec(select(Reward)).all()
    for row in rows:
        mapped = _REWARD_EN_BY_AR_TITLE.get((row.title or "").strip())
        if not mapped:
            continue
        title_en, description_en = mapped
        changed = False
        if not (getattr(row, "title_en", None) or "").strip():
            row.title_en = title_en
            changed = True
        if not (getattr(row, "description_en", None) or "").strip():
            row.description_en = description_en
            changed = True
        if changed:
            session.add(row)
            updated += 1
    if updated:
        session.commit()
    return updated


def seed_rewards_placeholders(session: Session) -> int:
    """Idempotent seed of coming_soon placeholders + English backfill.

    - Inserts any SEED_REWARDS title that is not already present.
    - Backfills missing English on existing rows (never overwrites edits).
    """
    from models import Reward

    existing = {
        (r.title or "").strip(): r for r in session.exec(select(Reward)).all()
    }
    inserted = 0
    for spec in SEED_REWARDS:
        key = (spec["title"] or "").strip()
        if key in existing:
            continue
        session.add(
            Reward(
                title=spec["title"],
                description=spec["description"],
                title_en=spec.get("title_en") or "",
                description_en=spec.get("description_en") or "",
                cost_points=None,
                type=spec["type"],
                partner_name=None,
                image_url=None,
                stock=None,
                active=True,
                starts_at=None,
                ends_at=None,
                min_level=0,
                coming_soon=True,
            )
        )
        inserted += 1
    if inserted:
        session.commit()
    backfilled = backfill_reward_english(session)
    return inserted + backfilled


def _rule_for(session: Session, event_type: str) -> Optional[PointsRule]:
    return session.exec(
        select(PointsRule).where(PointsRule.event_type == event_type)
    ).first()


def _multiplier_for(rule: PointsRule, tier: str) -> float:
    tier = (tier or "free").lower()
    if tier == "vip":
        return float(rule.tier_multiplier_vip or 1.0)
    if tier == "standard":
        return float(rule.tier_multiplier_standard or 1.0)
    return float(rule.tier_multiplier_free or 1.0)


def apply_offset_update(
    balance: PointsBalance,
    requested: Optional[int],
    *,
    now: Optional[datetime] = None,
) -> int:
    """Update trusted utc_offset_minutes per DST / 24h rules. Returns offset used."""
    now = now or _utcnow()
    if requested is None:
        return int(balance.utc_offset_minutes or DEFAULT_UTC_OFFSET_MINUTES)

    requested = int(requested)
    current = int(balance.utc_offset_minutes or DEFAULT_UTC_OFFSET_MINUTES)
    delta = abs(requested - current)
    if delta == 0:
        return current
    if delta <= 60:
        balance.utc_offset_minutes = requested
        balance.offset_updated_at = now
        return requested

    last = balance.offset_updated_at
    if last is None:
        balance.utc_offset_minutes = requested
        balance.offset_updated_at = now
        return requested
    if last.tzinfo is not None:
        last = last.replace(tzinfo=None)
    if (now - last) >= timedelta(hours=24):
        balance.utc_offset_minutes = requested
        balance.offset_updated_at = now
        return requested
    # Keep old offset for awarding
    return current


def validate_habit_day_key(
    *,
    day_key: date,
    offset_minutes: int,
    now: Optional[datetime] = None,
) -> bool:
    """Accept only the server-computed local today or yesterday — exactly.

    No multi-hour clock-skew fuzzing on the day boundary. A previous version
    additionally re-applied "yesterday" to each of {now, now+3h, now-3h};
    near local midnight that telescoped into ALSO accepting two days ago
    (e.g. at 02:49 local, now-3h already reads as "yesterday", and
    yesterday-1 is incorrectly "today-2"). The app submits one day_key per
    local day it already knows, so a plain {today, today-1} check is both
    sufficient and immune to that edge case.
    """
    now_aware = _utcnow_aware() if now is None else (
        now if now.tzinfo else now.replace(tzinfo=timezone.utc)
    )
    today = local_date_for(now_aware.replace(tzinfo=None), offset_minutes)
    return day_key in {today, today - timedelta(days=1)}


def _earned_today_daily(
    session: Session, user_id: int, local_day: date
) -> int:
    """Sum of daily-cadence points on local_day (for daily cap)."""
    rows = session.exec(
        select(PointsLedger).where(
            PointsLedger.user_id == user_id,
            PointsLedger.day_key == local_day,
        )
    ).all()
    total = 0
    for row in rows:
        if row.event_type in DAILY_EVENT_TYPES:
            total += int(row.points or 0)
    return total


def _earned_month_capped(
    session: Session, user_id: int, month_key: str
) -> int:
    """Sum of points in calendar month of day_key, excluding once-events."""
    rows = session.exec(
        select(PointsLedger).where(PointsLedger.user_id == user_id)
    ).all()
    total = 0
    for row in rows:
        if row.day_key.strftime("%Y-%m") != month_key:
            continue
        if row.event_type in ONCE_EVENT_TYPES or (
            row.event_type or ""
        ).startswith("streak_"):
            continue
        # weekly is capped
        total += int(row.points or 0)
    return total


def _find_by_idempotency(
    session: Session, user_id: int, idempotency_key: str
) -> Optional[PointsLedger]:
    return session.exec(
        select(PointsLedger).where(
            PointsLedger.user_id == user_id,
            PointsLedger.idempotency_key == idempotency_key,
        )
    ).first()


def _snapshot(balance: PointsBalance) -> AwardResult:
    return AwardResult(
        awarded=False,
        points=0,
        reason=None,
        spendable_balance=int(balance.spendable_balance or 0),
        lifetime_points=int(balance.lifetime_points or 0),
        level=int(balance.level or 0),
        streak_current=int(balance.streak_current or 0),
    )


def award_event(
    session: Session,
    *,
    user_id: int,
    event_type: str,
    day_key: date,
    idempotency_key: str,
    ref_id: Optional[str] = None,
    meta: Optional[dict] = None,
    user: Optional[User] = None,
    skip_day_validation: bool = False,
    utc_offset_minutes: Optional[int] = None,
) -> AwardResult:
    """Insert ledger row + bump balance in one transaction. Race-safe."""
    if not points_enabled():
        balance = get_or_create_balance(session, user_id)
        snap = _snapshot(balance)
        snap.reason = "disabled"
        snap.event_type = event_type
        return snap

    balance = get_or_create_balance(session, user_id)
    offset = apply_offset_update(balance, utc_offset_minutes)
    session.add(balance)
    session.commit()
    session.expire_all()
    balance = get_or_create_balance(session, user_id)

    if not skip_day_validation and event_type in HABIT_DAY_EVENTS:
        if not validate_habit_day_key(day_key=day_key, offset_minutes=offset):
            snap = _snapshot(balance)
            snap.reason = "invalid_day"
            snap.event_type = event_type
            return snap

    if event_type in AI_DAY_EVENTS:
        # AI events use UTC day_key; reject if not today/yesterday UTC
        utc_today = utc_date_for(_utcnow_aware())
        if day_key not in {utc_today, utc_today - timedelta(days=1)}:
            snap = _snapshot(balance)
            snap.reason = "invalid_day"
            snap.event_type = event_type
            return snap

    rule = _rule_for(session, event_type)
    if rule is None or not rule.active:
        snap = _snapshot(balance)
        snap.reason = "inactive_rule"
        snap.event_type = event_type
        return snap

    # Existing idempotency
    existing = _find_by_idempotency(session, user_id, idempotency_key)
    if existing is not None:
        snap = _snapshot(balance)
        snap.reason = "already_awarded"
        snap.event_type = event_type
        return snap

    if user is None:
        user = session.get(User, user_id)
    tier = effective_tier(user) if user is not None else "free"
    points = int(round(int(rule.points) * _multiplier_for(rule, tier)))
    if points <= 0:
        snap = _snapshot(balance)
        snap.reason = "zero_points"
        snap.event_type = event_type
        return snap

    cadence = rule.cadence

    # Caps: daily applies to daily-cadence only (bucket = event day_key).
    if cadence == "daily":
        earned_on_day = _earned_today_daily(session, user_id, day_key)
        if earned_on_day + points > DAILY_CAP:
            snap = _snapshot(balance)
            snap.reason = "cap_reached"
            snap.event_type = event_type
            return snap

    # Monthly cap applies to everything except once / streak_milestone.
    if cadence not in {"once", "streak_milestone"}:
        month_key = day_key.strftime("%Y-%m")
        if _earned_month_capped(session, user_id, month_key) + points > MONTHLY_CAP:
            snap = _snapshot(balance)
            snap.reason = "cap_reached"
            snap.event_type = event_type
            return snap

    new_level = level_for_lifetime(
        int(balance.lifetime_points or 0) + points
    )
    ledger = PointsLedger(
        user_id=user_id,
        event_type=event_type,
        points=points,
        day_key=day_key,
        ref_id=ref_id,
        idempotency_key=idempotency_key,
        created_at=_utcnow(),
        meta=meta or {},
    )
    try:
        # SAVEPOINT so a unique-key conflict only rolls back the award work,
        # not any outer transaction on this session (Postgres-safe).
        with session.begin_nested():
            session.add(ledger)
            session.flush()
            session.execute(
                text(
                    "UPDATE points_balance SET "
                    "spendable_balance = spendable_balance + :pts, "
                    "lifetime_points = lifetime_points + :pts, "
                    "level = :lvl, "
                    "updated_at = :ts "
                    "WHERE user_id = :uid"
                ),
                {
                    "pts": points,
                    "uid": user_id,
                    "lvl": new_level,
                    "ts": _utcnow(),
                },
            )
        session.commit()
    except IntegrityError:
        try:
            session.rollback()
        except Exception:
            pass
        balance = get_or_create_balance(session, user_id)
        snap = _snapshot(balance)
        snap.reason = "already_awarded"
        snap.event_type = event_type
        return snap

    session.expire_all()
    balance = get_or_create_balance(session, user_id)
    return AwardResult(
        awarded=True,
        points=points,
        reason=None,
        spendable_balance=int(balance.spendable_balance or 0),
        lifetime_points=int(balance.lifetime_points or 0),
        level=int(balance.level or 0),
        streak_current=int(balance.streak_current or 0),
        event_type=event_type,
    )


def safe_award_event(session: Session, **kwargs: Any) -> AwardResult:
    try:
        return award_event(session, **kwargs)
    except Exception:
        logger.exception("points award failed (non-fatal)")
        try:
            session.rollback()
        except Exception:
            pass
        try:
            bal = get_or_create_balance(session, kwargs["user_id"])
            snap = _snapshot(bal)
        except Exception:
            snap = AwardResult(reason="error")
        snap.reason = snap.reason or "error"
        snap.event_type = kwargs.get("event_type")
        return snap


def _ensure_grace_week(balance: PointsBalance, day: date) -> None:
    wk = week_key_for(day)
    if balance.grace_week_key != wk:
        balance.grace_week_key = wk
        balance.grace_used_this_week = False


def update_streak_on_routine_day(
    session: Session,
    *,
    user_id: int,
    routine_day: date,
    utc_offset_minutes: Optional[int] = None,
) -> PointsBalance:
    """Apply streak state machine for a local routine day (morning OR evening).

    Streak machine (5 lines):
    1. Same day as last_routine_day → no-op.
    2. Gap 1 (yesterday) → streak += 1.
    3. Gap 2 (one missed day) → if grace free this week, use it and streak += 1; else reset to 1.
    4. Gap >= 3 (two+ missed) → reset streak_current to 1, new streak_start_day.
    5. On increase, maybe award streak_* milestones (idempotency includes streak_start).
    """
    balance = get_or_create_balance(session, user_id)
    apply_offset_update(balance, utc_offset_minutes)
    _ensure_grace_week(balance, routine_day)

    last = balance.last_routine_day
    if last == routine_day:
        session.add(balance)
        session.commit()
        return balance

    if last is None:
        balance.streak_current = 1
        balance.streak_start_day = routine_day
    else:
        gap = (routine_day - last).days
        if gap <= 0:
            # Out-of-order / past day — do not advance streak backwards
            session.add(balance)
            session.commit()
            return balance
        if gap == 1:
            balance.streak_current = int(balance.streak_current or 0) + 1
        elif gap == 2:
            if not balance.grace_used_this_week:
                balance.grace_used_this_week = True
                balance.streak_current = int(balance.streak_current or 0) + 1
            else:
                balance.streak_current = 1
                balance.streak_start_day = routine_day
        else:
            # gap >= 3 → two or more consecutive missed days
            balance.streak_current = 1
            balance.streak_start_day = routine_day

    if balance.streak_start_day is None:
        balance.streak_start_day = routine_day
    balance.last_routine_day = routine_day
    if int(balance.streak_current or 0) > int(balance.streak_best or 0):
        balance.streak_best = int(balance.streak_current or 0)
    balance.updated_at = _utcnow()
    session.add(balance)
    session.commit()
    session.refresh(balance)

    # Milestones for this streak run
    streak = int(balance.streak_current or 0)
    start = balance.streak_start_day or routine_day
    for n in STREAK_MILESTONES:
        if streak >= n:
            safe_award_event(
                session,
                user_id=user_id,
                event_type=f"streak_{n}",
                day_key=routine_day,
                idempotency_key=f"streak_{n}:{start.isoformat()}",
                ref_id=start.isoformat(),
                meta={"streak": streak},
                skip_day_validation=True,
            )
            # refresh balance after possible award
            balance = get_or_create_balance(session, user_id)

    return balance


def count_routine_days_in_week(
    session: Session, user_id: int, day: date
) -> int:
    """Distinct LOCAL routine days in the Saturday-start week containing ``day``.

    Counts DISTINCT ``day_key`` values from points_ledger's routine_morning /
    routine_evening rows — NOT raw RoutineDailyCompletion rows. Those ledger
    rows only ever get written for a day_key that already passed
    ``validate_habit_day_key`` (today/yesterday local, ± skew), so a client
    cannot inflate the weekly goal by POSTing arbitrary past/future ``date``
    values to /routine/daily-completion. That row still saves (by design —
    offline/clock-skew UI state must not be lost), it simply never counts
    toward the 5-day goal if the day itself was invalid. Both slots on the
    same day naturally collapse to one distinct day_key here.
    """
    wk = week_key_for(day)
    saturday = date.fromisoformat(wk)
    end = saturday + timedelta(days=6)
    rows = session.exec(
        select(PointsLedger.day_key).where(
            PointsLedger.user_id == user_id,
            PointsLedger.event_type.in_(["routine_morning", "routine_evening"]),
            PointsLedger.day_key >= saturday,
            PointsLedger.day_key <= end,
        )
    ).all()
    return len(set(rows))


def maybe_award_weekly_goal(
    session: Session,
    *,
    user_id: int,
    routine_day: date,
) -> AwardResult:
    days = count_routine_days_in_week(session, user_id, routine_day)
    if days < 5:
        bal = get_or_create_balance(session, user_id)
        return _snapshot(bal)
    wk = week_key_for(routine_day)
    return safe_award_event(
        session,
        user_id=user_id,
        event_type="weekly_routine_goal",
        day_key=routine_day,
        idempotency_key=f"weekly_routine_goal:{wk}",
        ref_id=wk,
        meta={"routine_days": days},
        skip_day_validation=True,
    )


def on_routine_slot_completed(
    session: Session,
    *,
    user_id: int,
    day: date,
    slot: str,
    morning_now: bool,
    evening_now: bool,
    was_morning: bool,
    was_evening: bool,
    utc_offset_minutes: Optional[int] = None,
) -> AwardBatchResult:
    """Award points for False→True edges. Never claw back on uncheck."""
    results: list[AwardResult] = []
    balance = get_or_create_balance(session, user_id)
    offset = apply_offset_update(balance, utc_offset_minutes)
    session.add(balance)
    session.commit()

    if not validate_habit_day_key(day_key=day, offset_minutes=offset):
        snap = _snapshot(get_or_create_balance(session, user_id))
        return AwardBatchResult(
            awarded=False,
            points=0,
            reason="invalid_day",
            spendable_balance=snap.spendable_balance,
            lifetime_points=snap.lifetime_points,
            level=snap.level,
            streak_current=snap.streak_current,
            events=[],
        )

    slot_edge = False
    if slot == "morning" and morning_now and not was_morning:
        slot_edge = True
        results.append(
            safe_award_event(
                session,
                user_id=user_id,
                event_type="routine_morning",
                day_key=day,
                idempotency_key=f"routine_morning:{day.isoformat()}",
                utc_offset_minutes=offset,
                skip_day_validation=True,
            )
        )
    if slot == "evening" and evening_now and not was_evening:
        slot_edge = True
        results.append(
            safe_award_event(
                session,
                user_id=user_id,
                event_type="routine_evening",
                day_key=day,
                idempotency_key=f"routine_evening:{day.isoformat()}",
                utc_offset_minutes=offset,
                skip_day_validation=True,
            )
        )

    # Both bonus when the second slot just flipped True.
    if (
        slot_edge
        and morning_now
        and evening_now
        and (not was_morning or not was_evening)
    ):
        results.append(
            safe_award_event(
                session,
                user_id=user_id,
                event_type="routine_both_bonus",
                day_key=day,
                idempotency_key=f"routine_both_bonus:{day.isoformat()}",
                utc_offset_minutes=offset,
                skip_day_validation=True,
            )
        )

    if slot_edge:
        # first_routine once
        results.append(
            safe_award_event(
                session,
                user_id=user_id,
                event_type="first_routine",
                day_key=day,
                idempotency_key="first_routine",
                utc_offset_minutes=offset,
                skip_day_validation=True,
            )
        )
        update_streak_on_routine_day(
            session,
            user_id=user_id,
            routine_day=day,
            utc_offset_minutes=offset,
        )
        results.append(
            maybe_award_weekly_goal(session, user_id=user_id, routine_day=day)
        )

    balance = get_or_create_balance(session, user_id)
    awarded_pts = sum(r.points for r in results if r.awarded)
    any_awarded = any(r.awarded for r in results)
    reason = None
    if not any_awarded and results:
        reason = results[0].reason
    elif not slot_edge and not any_awarded:
        reason = "already_awarded"
    return AwardBatchResult(
        awarded=any_awarded,
        points=awarded_pts,
        reason=reason,
        spendable_balance=int(balance.spendable_balance or 0),
        lifetime_points=int(balance.lifetime_points or 0),
        level=int(balance.level or 0),
        streak_current=int(balance.streak_current or 0),
        events=results,
    )


def on_scan_success(
    session: Session,
    *,
    user_id: int,
    ref_id: Optional[str] = None,
) -> AwardBatchResult:
    """Award scan_daily (UTC day) + first_scan once. Call only after saved analysis."""
    utc_day = utc_date_for(_utcnow_aware())
    results = [
        safe_award_event(
            session,
            user_id=user_id,
            event_type="scan_daily",
            day_key=utc_day,
            idempotency_key=f"scan_daily:{utc_day.isoformat()}",
            ref_id=ref_id,
            skip_day_validation=True,
        ),
        safe_award_event(
            session,
            user_id=user_id,
            event_type="first_scan",
            day_key=utc_day,
            idempotency_key="first_scan",
            ref_id=ref_id,
            skip_day_validation=True,
        ),
    ]
    balance = get_or_create_balance(session, user_id)
    awarded_pts = sum(r.points for r in results if r.awarded)
    return AwardBatchResult(
        awarded=any(r.awarded for r in results),
        points=awarded_pts,
        reason=None if awarded_pts else (results[0].reason if results else None),
        spendable_balance=int(balance.spendable_balance or 0),
        lifetime_points=int(balance.lifetime_points or 0),
        level=int(balance.level or 0),
        streak_current=int(balance.streak_current or 0),
        events=results,
    )


def on_profile_complete(session: Session, *, user_id: int) -> AwardResult:
    bal = get_or_create_balance(session, user_id)
    day = local_date_for(_utcnow(), int(bal.utc_offset_minutes or DEFAULT_UTC_OFFSET_MINUTES))
    return safe_award_event(
        session,
        user_id=user_id,
        event_type="profile_complete",
        day_key=day,
        idempotency_key="profile_complete",
        skip_day_validation=True,
    )


def on_email_verified(session: Session, *, user_id: int) -> AwardResult:
    bal = get_or_create_balance(session, user_id)
    day = local_date_for(_utcnow(), int(bal.utc_offset_minutes or DEFAULT_UTC_OFFSET_MINUTES))
    return safe_award_event(
        session,
        user_id=user_id,
        event_type="email_verified",
        day_key=day,
        idempotency_key="email_verified",
        skip_day_validation=True,
    )


def effective_streak_at(
    balance: PointsBalance,
    *,
    today: date,
) -> tuple[int, bool]:
    """Read-time streak without waiting for the next routine event.

    Returns (current_for_display, grace_available).
    - gap 0–1: streak still active (today done, or yesterday done / today open).
    - gap 2: one missed day — alive if grace free this week, else 0.
    - gap >= 3: broken → 0. best_streak is never changed here.
    """
    stored = int(balance.streak_current or 0)
    last = balance.last_routine_day
    # Grace availability for *this* local week (reset if week rolled).
    wk = week_key_for(today)
    grace_used = bool(balance.grace_used_this_week) and balance.grace_week_key == wk
    grace_available = not grace_used

    if stored <= 0 or last is None:
        return 0, grace_available

    gap = (today - last).days
    if gap <= 1:
        return stored, grace_available
    if gap == 2:
        if grace_available:
            # Grace would absorb the miss; do not consume at read time.
            return stored, True
        return 0, False
    # gap >= 3 → two+ consecutive missed days already
    return 0, grace_available


def balance_payload(session: Session, user_id: int) -> dict[str, Any]:
    balance = get_or_create_balance(session, user_id)
    offset = int(balance.utc_offset_minutes or DEFAULT_UTC_OFFSET_MINUTES)
    today = local_date_for(_utcnow(), offset)
    progress = next_level_progress(int(balance.lifetime_points or 0))
    earned_today = _earned_today_daily(session, user_id, today)
    wk = week_key_for(today)
    routine_days = count_routine_days_in_week(session, user_id, today)

    mission_types = [
        ("app_open", 5),
        ("routine_morning", 10),
        ("routine_evening", 10),
        ("routine_both_bonus", 5),
        ("scan_daily", 3),
    ]
    missions = []
    utc_day = utc_date_for(_utcnow_aware())
    for et, pts in mission_types:
        rule = _rule_for(session, et)
        points_val = int(rule.points) if rule else pts
        mission_day = utc_day if et == "scan_daily" else today
        done = (
            session.exec(
                select(PointsLedger).where(
                    PointsLedger.user_id == user_id,
                    PointsLedger.event_type == et,
                    PointsLedger.day_key == mission_day,
                )
            ).first()
            is not None
        )
        missions.append({"event_type": et, "done": done, "points": points_val})

    current, grace_available = effective_streak_at(balance, today=today)

    return {
        "spendable_balance": int(balance.spendable_balance or 0),
        "lifetime_points": int(balance.lifetime_points or 0),
        "level": int(balance.level or 0),
        "level_progress": progress,
        "streak": {
            "current": current,
            "best": int(balance.streak_best or 0),
            "grace_available": grace_available,
        },
        "today": {
            "day_key": today.isoformat(),
            "earned_today": earned_today,
            "daily_cap_remaining": max(DAILY_CAP - earned_today, 0),
            "missions": missions,
        },
        "week": {
            "week_key": wk,
            "routine_days": routine_days,
            "goal": 5,
        },
    }


def ledger_rows(
    session: Session, user_id: int, *, limit: int = 30
) -> list[dict[str, Any]]:
    limit = max(1, min(int(limit), 100))
    rows = session.exec(
        select(PointsLedger)
        .where(PointsLedger.user_id == user_id)
        .order_by(PointsLedger.created_at.desc())
        .limit(limit)
    ).all()
    return [
        {
            "event_type": r.event_type,
            "points": int(r.points or 0),
            "day_key": r.day_key.isoformat(),
            "created_at": (r.created_at.isoformat() + "Z")
            if r.created_at and r.created_at.tzinfo is None
            else (r.created_at.isoformat() if r.created_at else None),
            "idempotency_key": r.idempotency_key,
        }
        for r in rows
    ]


def reconcile_user(session: Session, user_id: int) -> tuple[int, int, bool]:
    bal = session.get(PointsBalance, user_id)
    spendable = int(bal.spendable_balance or 0) if bal else 0
    total = session.exec(
        select(func.coalesce(func.sum(PointsLedger.points), 0)).where(
            PointsLedger.user_id == user_id
        )
    ).one()
    total_i = int(total or 0)
    return spendable, total_i, spendable == total_i
