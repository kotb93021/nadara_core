"""Strict subscription tier enforcement for Nadara / Sera APIs."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from fastapi import Depends, HTTPException, status
from sqlalchemy import func
from sqlmodel import Session, select

from database import get_session
from models import FeatureUsage, ScanHistory, User
from security import get_current_user_id

FEATURE_LOCKED_CODE = "FEATURE_LOCKED_UPGRADE_REQUIRED"
FEATURE_LIMIT_CODE = "FEATURE_LIMIT_REACHED"

TIER_RANK = {"free": 0, "standard": 1, "vip": 2, "luxury": 2}

# Per-feature policy by effective tier.
FEATURE_POLICIES: dict[str, dict[str, dict[str, Any]]] = {
    "product_scan": {
        "free": {"lifetime_limit": 3},
        "standard": {},
        "vip": {},
    },
    "ai_chat": {
        "free": {"forbidden": True, "required_tier": "standard"},
        "standard": {"daily_limit": 10},
        "vip": {},
    },
    "face_scan": {
        "free": {"forbidden": True, "required_tier": "standard"},
        "standard": {"monthly_limit": 1},
        "vip": {},
    },
    "ingredient_conflict": {
        "free": {"forbidden": True, "required_tier": "vip"},
        "standard": {"forbidden": True, "required_tier": "vip"},
        "vip": {},
    },
    "smart_alternatives": {
        "free": {"forbidden": True, "required_tier": "standard"},
        "standard": {},
        "vip": {},
    },
    # Gemini-backed but not previously rate-limited at all — cap to stop
    # cost-abuse DoS while keeping the feature available to every tier.
    "daily_tip": {
        "free": {"daily_limit": 5},
        "standard": {"daily_limit": 20},
        "vip": {},
    },
    "routine_generate": {
        "free": {"daily_limit": 3},
        "standard": {"daily_limit": 15},
        "vip": {},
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

    row = session.exec(
        select(FeatureUsage).where(
            FeatureUsage.user_id == user_id,
            FeatureUsage.feature_key == feature,
            FeatureUsage.period_key == period_key,
        )
    ).first()
    if row is None:
        row = FeatureUsage(
            user_id=user_id,
            feature_key=feature,
            period_key=period_key,
            count=1,
        )
    else:
        row.count = int(row.count or 0) + 1
    session.add(row)
    session.commit()
    session.refresh(row)
    return int(row.count)


def _product_scan_lifetime_count(session: Session, user_id: int) -> int:
    result = session.exec(
        select(func.count())
        .select_from(ScanHistory)
        .where(ScanHistory.user_id == user_id)
    ).one()
    return int(result or 0)


def enforce_feature_access(
    session: Session,
    user: User,
    feature: str,
    *,
    consume: bool = False,
) -> User:
    """Validate tier + quotas for a feature."""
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
                    required_tier="vip",
                    code=FEATURE_LIMIT_CODE,
                    limit=int(monthly_limit),
                ),
            )
        if consume:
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

        user: User = require_tier("standard", feature="ai_chat", daily_limit=10)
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
