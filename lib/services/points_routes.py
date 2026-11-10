"""Points + rewards HTTP API (JWT required)."""

from __future__ import annotations

from datetime import date
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, Field
from sqlmodel import Session, select

from database import get_session
from lib.limiter import limiter, user_or_ip_key
from lib.services.points_service import (
    CLIENT_REPORTABLE_EVENTS,
    REWARDS_REDEMPTION_ENABLED,
    apply_offset_update,
    balance_payload,
    get_or_create_balance,
    ledger_rows,
    localized_reward_fields,
    reward_code_for,
    points_enabled,
    run_in_award_session,
    safe_award_event,
    validate_habit_day_key,
)
from lib.services.api_errors import api_error
from lib.services.user_language import resolve_request_language
from models import PointsRule, Reward, User
from security import get_current_user_id

router = APIRouter(prefix="/api/v1", tags=["points"])


class PointsEventRequest(BaseModel):
    event_type: str
    day_key: str  # YYYY-MM-DD
    utc_offset_minutes: int = Field(..., ge=-840, le=840)
    idempotency_key: str = Field(..., min_length=1, max_length=128)


class PointsEventResponse(BaseModel):
    awarded: bool
    points: int
    reason: Optional[str] = None
    spendable_balance: int
    lifetime_points: int
    level: int
    streak_current: int


class RewardItem(BaseModel):
    id: int
    title: str
    description: str
    cost_points: Optional[int] = None
    type: str
    # Stable catalog code — prefer over display text for client l10n.
    code: str = "discount_coupon"
    partner_name: Optional[str] = None
    image_url: Optional[str] = None
    stock: Optional[int] = None
    active: bool
    min_level: int
    coming_soon: bool


class PointsRuleItem(BaseModel):
    event_type: str
    points: int
    cadence: str
    active: bool


@router.post("/points/events", response_model=PointsEventResponse)
@limiter.limit("30/minute", key_func=user_or_ip_key)
def post_points_event(
    request: Request,
    payload: PointsEventRequest,
    language: str | None = Query(default=None),
    user_id: int = Depends(get_current_user_id),
    session: Session = Depends(get_session),
):
    _ = request  # required by SlowAPI
    user = session.get(User, user_id)
    lang = resolve_request_language(language, user)
    event_type = (payload.event_type or "").strip()
    if event_type not in CLIENT_REPORTABLE_EVENTS:
        raise api_error(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "points_event_type_forbidden",
            language=lang,
        )
    try:
        day = date.fromisoformat(payload.day_key.strip()[:10])
    except ValueError as exc:
        raise api_error(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "points_day_key_invalid",
            language=lang,
        ) from exc

    if not points_enabled():
        bal = get_or_create_balance(session, user_id)
        session.commit()
        return PointsEventResponse(
            awarded=False,
            points=0,
            reason="disabled",
            spendable_balance=int(bal.spendable_balance or 0),
            lifetime_points=int(bal.lifetime_points or 0),
            level=int(bal.level or 0),
            streak_current=int(bal.streak_current or 0),
        )

    balance = get_or_create_balance(session, user_id)
    offset = apply_offset_update(balance, payload.utc_offset_minutes)
    session.add(balance)
    session.commit()

    if not validate_habit_day_key(day_key=day, offset_minutes=offset):
        bal = get_or_create_balance(session, user_id)
        return PointsEventResponse(
            awarded=False,
            points=0,
            reason="invalid_day",
            spendable_balance=int(bal.spendable_balance or 0),
            lifetime_points=int(bal.lifetime_points or 0),
            level=int(bal.level or 0),
            streak_current=int(bal.streak_current or 0),
        )

    # Award in its own session (Postgres IntegrityError isolation).
    result = run_in_award_session(
        safe_award_event,
        user_id=user_id,
        event_type=event_type,
        day_key=day,
        idempotency_key=payload.idempotency_key.strip(),
        utc_offset_minutes=offset,
        skip_day_validation=True,
    )
    return PointsEventResponse(
        awarded=result.awarded,
        points=result.points,
        reason=result.reason,
        spendable_balance=result.spendable_balance,
        lifetime_points=result.lifetime_points,
        level=result.level,
        streak_current=result.streak_current,
    )


@router.get("/points/balance")
def get_points_balance(
    user_id: int = Depends(get_current_user_id),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    return balance_payload(session, user_id)


@router.get("/points/summary")
def get_points_summary(
    user_id: int = Depends(get_current_user_id),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    """Alias of balance — contract / older clients may call /summary."""
    return balance_payload(session, user_id)


@router.get("/points/rules", response_model=list[PointsRuleItem])
def get_points_rules(
    user_id: int = Depends(get_current_user_id),
    session: Session = Depends(get_session),
):
    """Active award rules (post-halving amounts). Auth required."""
    _ = user_id
    rows = session.exec(
        select(PointsRule).where(PointsRule.active == True).order_by(PointsRule.event_type)  # noqa: E712
    ).all()
    return [
        PointsRuleItem(
            event_type=str(r.event_type),
            points=int(r.points or 0),
            cadence=str(getattr(r, "cadence", "") or ""),
            active=bool(r.active),
        )
        for r in rows
    ]


@router.get("/points/ledger")
def get_points_ledger(
    limit: int = Query(default=30, ge=1, le=100),
    user_id: int = Depends(get_current_user_id),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    return {"events": ledger_rows(session, user_id, limit=limit)}


@router.get("/rewards", response_model=list[RewardItem])
def list_rewards(
    language: str | None = Query(default=None),
    user_id: int = Depends(get_current_user_id),
    session: Session = Depends(get_session),
):
    user = session.get(User, user_id)
    resolved = resolve_request_language(language, user)
    rows = session.exec(
        select(Reward).where(Reward.active == True).order_by(Reward.id)  # noqa: E712
    ).all()
    out: list[RewardItem] = []
    for r in rows:
        title, description = localized_reward_fields(r, resolved)
        out.append(
            RewardItem(
                id=int(r.id or 0),
                title=title,
                description=description,
                cost_points=r.cost_points,
                type=r.type,
                code=reward_code_for(r),
                partner_name=r.partner_name,
                image_url=r.image_url,
                stock=r.stock,
                active=bool(r.active),
                min_level=int(r.min_level or 0),
                coming_soon=bool(r.coming_soon),
            )
        )
    return out


@router.post("/rewards/{reward_id}/redeem")
def redeem_reward(
    reward_id: int,
    user_id: int = Depends(get_current_user_id),
    session: Session = Depends(get_session),
):
    _ = (reward_id, user_id, session)
    if not REWARDS_REDEMPTION_ENABLED:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "coming_soon"},
        )
    raise HTTPException(
        status_code=status.HTTP_409_CONFLICT,
        detail={"code": "coming_soon"},
    )
