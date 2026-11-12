"""Strict subscription tier enforcement for Nadara / Ciloria APIs."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import Depends, HTTPException, status
from sqlalchemy import func, update
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from database import get_session
from models import FeatureUsage, ScanHistory, User
from security import get_current_user_id

FEATURE_LOCKED_CODE = "FEATURE_LOCKED_UPGRADE_REQUIRED"
FEATURE_LIMIT_CODE = "FEATURE_LIMIT_REACHED"

TIER_RANK = {"free": 0, "standard": 1, "vip": 2, "luxury": 2}

# "vip": {} intentionally still means unlimited for real usage — every
# vip cap below is a generous safety-net (10-30x any plausible legitimate
# daily use) that only kicks in for a compromised/shared/scripted account,
# so it never contradicts the "VIP = unlimited" promise in practice while
# still capping Gemini cost exposure per audit finding.
# Per-feature policy by effective tier.
FEATURE_POLICIES: dict[str, dict[str, dict[str, Any]]] = {
    "product_scan": {
        # Free accounts get 3 camera scans per calendar month (UTC).
        "free": {"monthly_limit": 3},
        "standard": {},
        "vip": {"daily_limit": 100},
    },
    "face_scan": {
        "free": {"forbidden": True, "required_tier": "standard"},
        "standard": {"monthly_limit": 1},
        "vip": {"monthly_limit": 60},
    },
    # Face-shape attribute (mostly one-shot); separate from progress face_scan quota.
    "face_shape": {
        "free": {"forbidden": True, "required_tier": "standard"},
        "standard": {"lifetime_limit": 3},
        "vip": {"monthly_limit": 20},
    },
    # Personal color analysis (undertone + season). Detailed 12-season is VIP-only in API.
    "color_analysis": {
        "free": {"forbidden": True, "required_tier": "standard"},
        "standard": {"lifetime_limit": 3},
        "vip": {"monthly_limit": 20},
    },
    # Visual skin-type + sensitivity classify — basic profile attribute (free+).
    # Light lifetime cap only to curb Gemini abuse, not a paywall.
    "skin_type_detect": {
        "free": {"lifetime_limit": 5},
        "standard": {"lifetime_limit": 10},
        "vip": {"monthly_limit": 30},
    },
    # 15-day VIP treatment course suggested after a low face-scan score.
    "treatment_course": {
        "free": {"forbidden": True, "required_tier": "vip"},
        "standard": {"forbidden": True, "required_tier": "vip"},
        "vip": {},
    },
    # Dedicated POST /api/v1/conflicts/check consumes these daily caps.
    # Scan/routine still compute tips for every tier; VIP gets full cards,
    # Free/Standard get ingredient_conflicts_basic only (empty full list).
    "ingredient_conflict": {
        "free": {"daily_limit": 30},
        "standard": {"daily_limit": 30},
        "vip": {"daily_limit": 100},
    },
    # DEPRECATED (PROMPT 30F): smart_alternatives is no longer consulted by any
    # endpoint (PROMPT 26 removed product picks; scan always returns []). Keep
    # the policy entry so effective_tier / can_access_feature stay stable for
    # older clients and docs — do not change who can use what.
    # Historically this was a soft toggle inside the product-scan response,
    # already bounded indirectly by product_scan's own per-tier limit.
    "smart_alternatives": {
        "free": {"forbidden": True, "required_tier": "standard"},
        "standard": {},
        "vip": {},
    },
    # Free-tier core features stay wide open aside from product_scan's monthly
    # 3-scan camera limit and ai_chat (locked). Do not re-introduce daily caps
    # on tip/basic-routine for free.
    "daily_tip": {
        "free": {},
        "standard": {},
        "vip": {"daily_limit": 100},  # safety-net only
    },
    # Basic profile-based home routine — always free, unlimited.
    "routine_generate": {
        "free": {},
        "standard": {},
        "vip": {"daily_limit": 50},  # safety-net only
    },
    # Building a routine FROM owned products is paid-only. Free accounts
    # keep the basic profile-based routine above; this is the upgrade gate.
    "routine_from_products": {
        "free": {"forbidden": True, "required_tier": "standard"},
        "standard": {},
        "vip": {"daily_limit": 40},  # safety-net only
    },
    # AI chat v2 — Free locked; Standard 3/day; VIP 20/day (UTC calendar day,
    # same FeatureUsage period_key as other daily_limit features). Quota is
    # reserve-then-settle in chat routes (not consume=True here).
    "ai_chat": {
        "free": {"forbidden": True, "required_tier": "standard"},
        "standard": {"daily_limit": 3},
        "vip": {"daily_limit": 20},
    },
}


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def effective_tier(user: User) -> str:
    tier = (user.subscription_tier or "free").strip().lower()
    if tier == "luxury":
        tier = "vip"
    if tier not in TIER_RANK:
        tier = "free"
    expires = user.subscription_expires_at
    if tier != "free" and expires is not None:
        exp = expires if expires.tzinfo else expires.replace(tzinfo=timezone.utc)
        if exp <= _utcnow():
            return "free"
    return tier


def tier_at_least(user_tier: str, required: str) -> bool:
    return TIER_RANK.get(user_tier, 0) >= TIER_RANK.get(required, 0)


def _locked_detail(
    *,
    feature: str,
    required_tier: str,
    code: str = FEATURE_LOCKED_CODE,
    limit: int | None = None,
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "code": code,
        "feature": feature,
        "required_tier": required_tier,
        "message": code,
    }
    if limit is not None:
        payload["limit"] = limit
    return payload


def _period_key_daily() -> str:
    return _utcnow().date().isoformat()


def _period_key_monthly() -> str:
    now = _utcnow()
    return f"{now.year:04d}-{now.month:02d}"


def _get_usage_count(
    session: Session,
    *,
    user_id: int,
    feature: str,
    period_key: str,
) -> int:
    row = session.exec(
        select(FeatureUsage).where(
            FeatureUsage.user_id == user_id,
            FeatureUsage.feature_key == feature,
            FeatureUsage.period_key == period_key,
        )
    ).first()
    return int(row.count) if row else 0


def increment_usage(
    session: Session,
    *,
    user_id: int,
    feature: str,
    period: str,
) -> int:
    """Increment usage counter. period: daily | monthly | lifetime."""
    if period == "daily":
        period_key = _period_key_daily()
    elif period == "monthly":
        period_key = _period_key_monthly()
    else:
        period_key = "lifetime"

    match = (
        (FeatureUsage.user_id == user_id)
        & (FeatureUsage.feature_key == feature)
        & (FeatureUsage.period_key == period_key)
    )

    # Atomic `count = count + 1` at the SQL level — avoids the classic
    # read-count-in-Python-then-write-it-back "lost update" race that a
    # plain SELECT + `row.count += 1` + commit would have under concurrent
    # requests for the same (user, feature, period).
    result = session.execute(
        update(FeatureUsage).where(match).values(count=FeatureUsage.count + 1)
    )
    session.commit()

    if result.rowcount == 0:
        # No row yet for this period — insert the first one. If another
        # concurrent request inserts first, the unique index rejects ours;
        # fall back to the atomic UPDATE above instead of double-counting.
        try:
            session.add(
                FeatureUsage(
                    user_id=user_id,
                    feature_key=feature,
                    period_key=period_key,
                    count=1,
                )
            )
            session.commit()
        except IntegrityError:
            session.rollback()
            session.execute(
                update(FeatureUsage)
                .where(match)
                .values(count=FeatureUsage.count + 1)
            )
            session.commit()

    row = session.exec(select(FeatureUsage).where(match)).first()
    return int(row.count) if row else 0


def daily_limit_for(user: User, feature: str) -> int | None:
    """Return the numeric daily_limit for the user's effective tier, or None."""
    tier = effective_tier(user)
    policy = FEATURE_POLICIES.get(feature, {}).get(tier, {"forbidden": True})
    if policy.get("forbidden"):
        return None
    limit = policy.get("daily_limit")
    return int(limit) if limit is not None else None


def utc_day_resets_at(now: datetime | None = None) -> datetime:
    """Next UTC midnight after ``now`` (chat / FeatureUsage day boundary).

    Chat quotas intentionally use UTC calendar days — the same clock as
    ``_period_key_daily()`` / FeatureUsage — not the device-local checklist day.
    Clients should display ``resets_at`` in the user's local timezone.
    """
    current = now or _utcnow()
    if current.tzinfo is None:
        current = current.replace(tzinfo=timezone.utc)
    else:
        current = current.astimezone(timezone.utc)
    next_midnight = datetime(
        current.year, current.month, current.day, tzinfo=timezone.utc
    ) + timedelta(days=1)
    return next_midnight


def get_daily_usage_count(
    session: Session,
    *,
    user_id: int,
    feature: str,
) -> int:
    return _get_usage_count(
        session,
        user_id=user_id,
        feature=feature,
        period_key=_period_key_daily(),
    )


def try_reserve_daily_usage(
    session: Session,
    *,
    user_id: int,
    feature: str,
    limit: int,
) -> tuple[bool, int]:
    """Atomically reserve one daily slot if ``count < limit``.

    Uses a short conditional UPDATE (no lock held across Gemini latency).
    Returns ``(reserved, count_after)``. Callers must ``release_daily_usage``
    if generation fails / is blocked / falls back.
    """
    if limit <= 0:
        return False, get_daily_usage_count(
            session, user_id=user_id, feature=feature
        )

    period_key = _period_key_daily()
    match = (
        (FeatureUsage.user_id == user_id)
        & (FeatureUsage.feature_key == feature)
        & (FeatureUsage.period_key == period_key)
    )

    result = session.execute(
        update(FeatureUsage)
        .where(match, FeatureUsage.count < int(limit))
        .values(count=FeatureUsage.count + 1)
    )
    session.commit()
    if result.rowcount == 1:
        row = session.exec(select(FeatureUsage).where(match)).first()
        return True, int(row.count) if row else 1

    row = session.exec(select(FeatureUsage).where(match)).first()
    if row is not None:
        return False, int(row.count)

    # No row yet — insert the first reservation.
    try:
        session.add(
            FeatureUsage(
                user_id=user_id,
                feature_key=feature,
                period_key=period_key,
                count=1,
            )
        )
        session.commit()
        return True, 1
    except IntegrityError:
        session.rollback()
        result = session.execute(
            update(FeatureUsage)
            .where(match, FeatureUsage.count < int(limit))
            .values(count=FeatureUsage.count + 1)
        )
        session.commit()
        row = session.exec(select(FeatureUsage).where(match)).first()
        used = int(row.count) if row else 0
        return result.rowcount == 1, used


def release_daily_usage(
    session: Session,
    *,
    user_id: int,
    feature: str,
) -> int:
    """Release a previously reserved daily slot (floor at 0)."""
    period_key = _period_key_daily()
    match = (
        (FeatureUsage.user_id == user_id)
        & (FeatureUsage.feature_key == feature)
        & (FeatureUsage.period_key == period_key)
    )
    session.execute(
        update(FeatureUsage)
        .where(match, FeatureUsage.count > 0)
        .values(count=FeatureUsage.count - 1)
    )
    session.commit()
    row = session.exec(select(FeatureUsage).where(match)).first()
    return int(row.count) if row else 0


def _quota_scan_filter():
    """PROMPT 50C — identity_only + model_knowledge (unverified) do not count."""
    from sqlalchemy import and_, or_

    return and_(
        or_(
            ScanHistory.analysis_source.is_(None),
            ScanHistory.analysis_source != "identity_only",
        ),
        or_(
            ScanHistory.ingredients_source.is_(None),
            ScanHistory.ingredients_source != "model_knowledge",
        ),
    )


def _product_scan_lifetime_count(session: Session, user_id: int) -> int:
    result = session.exec(
        select(func.count())
        .select_from(ScanHistory)
        .where(ScanHistory.user_id == user_id, _quota_scan_filter())
    ).one()
    return int(result or 0)


def _product_scan_monthly_count(session: Session, user_id: int) -> int:
    """Count product scans created in the current UTC calendar month."""
    now = _utcnow()
    month_start = datetime(now.year, now.month, 1)
    if now.month == 12:
        next_month = datetime(now.year + 1, 1, 1)
    else:
        next_month = datetime(now.year, now.month + 1, 1)
    result = session.exec(
        select(func.count())
        .select_from(ScanHistory)
        .where(
            ScanHistory.user_id == user_id,
            ScanHistory.scan_date >= month_start,
            ScanHistory.scan_date < next_month,
            _quota_scan_filter(),
        )
    ).one()
    return int(result or 0)


def enforce_feature_access(
    session: Session,
    user: User,
    feature: str,
    *,
    consume: bool = False,
    ignore_quota: bool = False,
) -> User:
    """Validate tier + quotas for a feature.

    ignore_quota=True still enforces the forbidden/tier gate, but skips
    numeric daily/monthly/lifetime limits and never increments usage. Used
    for necessary UX regenerations (e.g. regenerating a routine after an
    app-language switch) so a free user who already hit today's cap is not
    stuck staring at a FEATURE_LIMIT_REACHED error on the home screen.
    """
    if feature not in FEATURE_POLICIES:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Unknown feature policy: {feature}",
        )

    tier = effective_tier(user)
    policy = FEATURE_POLICIES[feature].get(tier, {"forbidden": True})

    if policy.get("forbidden"):
        required = str(policy.get("required_tier") or "standard")
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=_locked_detail(feature=feature, required_tier=required),
        )

    if ignore_quota:
        return user

    lifetime_limit = policy.get("lifetime_limit")
    if lifetime_limit is not None:
        if feature == "product_scan":
            used = _product_scan_lifetime_count(session, user.user_id or 0)
        else:
            used = _get_usage_count(
                session,
                user_id=user.user_id or 0,
                feature=feature,
                period_key="lifetime",
            )
        if used >= int(lifetime_limit):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=_locked_detail(
                    feature=feature,
                    required_tier="standard",
                    code=FEATURE_LIMIT_CODE,
                    limit=int(lifetime_limit),
                ),
            )

    daily_limit = policy.get("daily_limit")
    if daily_limit is not None:
        used = _get_usage_count(
            session,
            user_id=user.user_id or 0,
            feature=feature,
            period_key=_period_key_daily(),
        )
        if used >= int(daily_limit):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=_locked_detail(
                    feature=feature,
                    required_tier="vip",
                    code=FEATURE_LIMIT_CODE,
                    limit=int(daily_limit),
                ),
            )
        if consume:
            increment_usage(
                session,
                user_id=user.user_id or 0,
                feature=feature,
                period="daily",
            )

    monthly_limit = policy.get("monthly_limit")
    if monthly_limit is not None:
        if feature == "product_scan":
            used = _product_scan_monthly_count(session, user.user_id or 0)
        else:
            used = _get_usage_count(
                session,
                user_id=user.user_id or 0,
                feature=feature,
                period_key=_period_key_monthly(),
            )
        if used >= int(monthly_limit):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=_locked_detail(
                    feature=feature,
                    required_tier="standard",
                    code=FEATURE_LIMIT_CODE,
                    limit=int(monthly_limit),
                ),
            )
        if consume and feature != "product_scan":
            increment_usage(
                session,
                user_id=user.user_id or 0,
                feature=feature,
                period="monthly",
            )

    return user


def can_access_feature(user: User, feature: str) -> bool:
    tier = effective_tier(user)
    policy = FEATURE_POLICIES.get(feature, {}).get(tier, {"forbidden": True})
    return not bool(policy.get("forbidden"))


def require_tier(
    min_tier: str = "free",
    *,
    feature: str | None = None,
    monthly_limit: int | None = None,
    daily_limit: int | None = None,
    lifetime_limit: int | None = None,
    consume: bool = False,
) -> Any:
    """
    FastAPI dependency factory (decorator-style usage):

        user: User = require_tier("standard", feature="face_scan", daily_limit=10)
    """

    def _dependency(
        user_id: int = Depends(get_current_user_id),
        session: Session = Depends(get_session),
    ) -> User:
        user = session.get(User, user_id)
        if user is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="User not found.",
            )

        tier = effective_tier(user)
        required = "vip" if min_tier.strip().lower() == "luxury" else min_tier
        if not tier_at_least(tier, required):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=_locked_detail(
                    feature=feature or "premium",
                    required_tier=required,
                ),
            )

        if feature:
            if any(
                x is not None for x in (daily_limit, monthly_limit, lifetime_limit)
            ):
                policy = FEATURE_POLICIES.get(feature, {}).get(tier, {})
                if policy.get("forbidden"):
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail=_locked_detail(
                            feature=feature,
                            required_tier=str(
                                policy.get("required_tier") or min_tier
                            ),
                        ),
                    )
                if lifetime_limit is not None:
                    used = (
                        _product_scan_lifetime_count(session, user_id)
                        if feature == "product_scan"
                        else _get_usage_count(
                            session,
                            user_id=user_id,
                            feature=feature,
                            period_key="lifetime",
                        )
                    )
                    if used >= lifetime_limit:
                        raise HTTPException(
                            status_code=status.HTTP_403_FORBIDDEN,
                            detail=_locked_detail(
                                feature=feature,
                                required_tier="standard",
                                code=FEATURE_LIMIT_CODE,
                                limit=lifetime_limit,
                            ),
                        )
                if daily_limit is not None:
                    used = _get_usage_count(
                        session,
                        user_id=user_id,
                        feature=feature,
                        period_key=_period_key_daily(),
                    )
                    if used >= daily_limit:
                        raise HTTPException(
                            status_code=status.HTTP_403_FORBIDDEN,
                            detail=_locked_detail(
                                feature=feature,
                                required_tier="vip",
                                code=FEATURE_LIMIT_CODE,
                                limit=daily_limit,
                            ),
                        )
                    if consume:
                        increment_usage(
                            session,
                            user_id=user_id,
                            feature=feature,
                            period="daily",
                        )
                if monthly_limit is not None:
                    used = _get_usage_count(
                        session,
                        user_id=user_id,
                        feature=feature,
                        period_key=_period_key_monthly(),
                    )
                    if used >= monthly_limit:
                        raise HTTPException(
                            status_code=status.HTTP_403_FORBIDDEN,
                            detail=_locked_detail(
                                feature=feature,
                                required_tier="vip",
                                code=FEATURE_LIMIT_CODE,
                                limit=monthly_limit,
                            ),
                        )
                    if consume:
                        increment_usage(
                            session,
                            user_id=user_id,
                            feature=feature,
                            period="monthly",
                        )
                return user

            return enforce_feature_access(session, user, feature, consume=consume)

        return user

    return Depends(_dependency)


def require_feature(feature: str, *, consume: bool = False) -> Any:
    """Shorthand: enforce FEATURE_POLICIES for ``feature``."""
    return require_tier("free", feature=feature, consume=consume)
