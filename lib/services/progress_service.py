"""Coins / progression helpers (Phase 2+)."""

from __future__ import annotations

from sqlmodel import Session, select

from models import CoinTransaction, UserProgress

FIRST_FACE_SHAPE_BONUS = 20
ACTION_NEW_TEST_FIRST_TIME = "new_test_first_time"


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


def award_first_face_shape_bonus(session: Session, user_id: int) -> bool:
    """Award +20 coins once for the user's first face-shape analysis.

    Returns True if a new transaction was written.
    """
    # Idempotent: only one new_test_first_time ledger row for face-shape kickoff.
    existing = session.exec(
        select(CoinTransaction).where(
            CoinTransaction.user_id == user_id,
            CoinTransaction.action_type == ACTION_NEW_TEST_FIRST_TIME,
        )
    ).first()
    if existing is not None:
        return False

    progress = get_or_create_user_progress(session, user_id)
    progress.coins_balance = int(progress.coins_balance or 0) + FIRST_FACE_SHAPE_BONUS
    session.add(progress)
    session.add(
        CoinTransaction(
            user_id=user_id,
            action_type=ACTION_NEW_TEST_FIRST_TIME,
            coins_earned=FIRST_FACE_SHAPE_BONUS,
        )
    )
    session.commit()
    return True
