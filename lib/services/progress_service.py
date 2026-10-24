"""LEGACY FROZEN — coins helpers. Do not call from live routes.

Replaced by lib.services.points_service. TODO: delete after points launch.
"""

from __future__ import annotations

from sqlmodel import Session, select

from models import CoinTransaction, UserProgress

FIRST_TEST_BONUS = 20
ACTION_FACE_SHAPE_FIRST = "new_test_first_time"
ACTION_COLOR_ANALYSIS_FIRST = "color_analysis_first_time"


def get_or_create_user_progress(session: Session, user_id: int) -> UserProgress:
    row = session.exec(
        select(UserProgress).where(UserProgress.user_id == user_id)
    ).first()
    if row is not None:
        return row
    row = UserProgress(user_id=user_id)
    session.add(row)
    session.commit()
    session.refresh(row)
    return row


def _award_first_bonus(
    session: Session,
    user_id: int,
    *,
    action_type: str,
    coins: int = FIRST_TEST_BONUS,
) -> bool:
    """Award coins once for a given first-time action_type. Idempotent."""
    existing = session.exec(
        select(CoinTransaction).where(
            CoinTransaction.user_id == user_id,
            CoinTransaction.action_type == action_type,
        )
    ).first()
    if existing is not None:
        return False

    progress = get_or_create_user_progress(session, user_id)
    progress.coins_balance = int(progress.coins_balance or 0) + coins
    session.add(progress)
    session.add(
        CoinTransaction(
            user_id=user_id,
            action_type=action_type,
            coins_earned=coins,
        )
    )
    session.commit()
    return True


def award_first_face_shape_bonus(session: Session, user_id: int) -> bool:
    """Award +20 coins once for the user's first accepted face-shape analysis."""
    return _award_first_bonus(
        session,
        user_id,
        action_type=ACTION_FACE_SHAPE_FIRST,
    )


def award_first_color_analysis_bonus(session: Session, user_id: int) -> bool:
    """Award +20 coins once for the user's first accepted color analysis."""
    return _award_first_bonus(
        session,
        user_id,
        action_type=ACTION_COLOR_ANALYSIS_FIRST,
    )
