"""Account deletion purge — hard-delete personal data; de-identify payments.

Payment/transaction rows are kept for accounting (amounts, dates, Paymob ids)
with ``user_id`` set to NULL. Everything else keyed to the user is removed.

Images: product/face scans are processed in-memory only — no disk/object
storage paths exist in this codebase to delete.
"""

from __future__ import annotations

import secrets

from sqlmodel import Session, select

from models import (
    ChatMessage,
    CoinTransaction,
    FaceScan,
    FeatureUsage,
    MenstrualCycle,
    PaymentOrder,
    PointsBalance,
    PointsLedger,
    PromoRedemption,
    RewardRedemption,
    RoutineDailyCompletion,
    ScanHistory,
    SkinProfile,
    User,
    UserCourse,
    UserLatestRoutine,
    UserProgress,
)

# Personal tables fully removed. paymentorder is de-identified, not wiped.
# rewards catalog is global (not per-user) — not purged.
PURGE_COVERAGE = (
    "chat_messages",
    "user_latest_routine",
    "user_course",
    "skinprofile",
    "menstrualcycle",
    "scanhistory",
    "facescan",
    "featureusage",
    "paymentorder_deidentified",
    "promoredemption",
    "routine_daily_completion",
    "user_progress",
    "coin_transactions",
    "points_ledger",
    "points_balance",
    "reward_redemption",
    "user",
)


def _wipe(session: Session, model, user_id: int) -> int:
    rows = session.exec(select(model).where(model.user_id == user_id)).all()
    for row in rows:
        session.delete(row)
    return len(rows)


def purge_user_data(session: Session, user_id: int, *, commit: bool = True) -> dict[str, int]:
    """Remove (or de-identify) all per-user data for ``user_id``.

    Idempotent: if the user row is already gone, still clears any orphaned
    child rows and returns zeros / leftover counts. Does not raise.

    When ``commit=False``, the caller owns the transaction (endpoint path).
    """
    counts: dict[str, int] = {
        "chat_messages": _wipe(session, ChatMessage, user_id),
        "user_latest_routine": _wipe(session, UserLatestRoutine, user_id),
        "user_course": _wipe(session, UserCourse, user_id),
        "scanhistory": _wipe(session, ScanHistory, user_id),
        "facescan": _wipe(session, FaceScan, user_id),
        "menstrualcycle": _wipe(session, MenstrualCycle, user_id),
        "featureusage": _wipe(session, FeatureUsage, user_id),
        "promoredemption": _wipe(session, PromoRedemption, user_id),
        "routine_daily_completion": _wipe(session, RoutineDailyCompletion, user_id),
        "coin_transactions": _wipe(session, CoinTransaction, user_id),
        "points_ledger": _wipe(session, PointsLedger, user_id),
        "reward_redemption": _wipe(session, RewardRedemption, user_id),
    }

    # Payments: keep for accounting; drop the person link.
    # merchant_order_id historically embeds user_id (`sera_{user_id}_…`) —
    # rewrite it so the retained row cannot be rejoined to a person.
    payment_rows = session.exec(
        select(PaymentOrder).where(PaymentOrder.user_id == user_id)
    ).all()
    for order in payment_rows:
        order.user_id = None
        # Random opaque id only — do not embed order_pk/user_id.
        order.merchant_order_id = f"deleted_{secrets.token_hex(16)}"
        session.add(order)
    counts["paymentorder_deidentified"] = len(payment_rows)

    skin = session.exec(
        select(SkinProfile).where(SkinProfile.user_id == user_id)
    ).first()
    if skin is not None:
        session.delete(skin)
        counts["skinprofile"] = 1
    else:
        counts["skinprofile"] = 0

    progress = session.exec(
        select(UserProgress).where(UserProgress.user_id == user_id)
    ).first()
    if progress is not None:
        session.delete(progress)
        counts["user_progress"] = 1
    else:
        counts["user_progress"] = 0

    points_bal = session.get(PointsBalance, user_id)
    if points_bal is not None:
        session.delete(points_bal)
        counts["points_balance"] = 1
    else:
        counts["points_balance"] = 0

    user = session.get(User, user_id)
    if user is not None:
        # Clear verification / reset tokens with the user row (same columns).
        session.delete(user)
        counts["user"] = 1
    else:
        counts["user"] = 0

    if commit:
        session.commit()

    return counts


def assert_user_fully_purged(session: Session, user_id: int) -> None:
    """Raise AssertionError if any personal row still references user_id."""
    checks = [
        ("user", session.get(User, user_id) is not None),
        (
            "chat_messages",
            bool(
                session.exec(
                    select(ChatMessage).where(ChatMessage.user_id == user_id)
                ).first()
            ),
        ),
        (
            "user_latest_routine",
            bool(
                session.exec(
                    select(UserLatestRoutine).where(
                        UserLatestRoutine.user_id == user_id
                    )
                ).first()
            ),
        ),
        (
            "scanhistory",
            bool(
                session.exec(
                    select(ScanHistory).where(ScanHistory.user_id == user_id)
                ).first()
            ),
        ),
        (
            "facescan",
            bool(
                session.exec(select(FaceScan).where(FaceScan.user_id == user_id)).first()
            ),
        ),
        (
            "menstrualcycle",
            bool(
                session.exec(
                    select(MenstrualCycle).where(MenstrualCycle.user_id == user_id)
                ).first()
            ),
        ),
        (
            "featureusage",
            bool(
                session.exec(
                    select(FeatureUsage).where(FeatureUsage.user_id == user_id)
                ).first()
            ),
        ),
        (
            "promoredemption",
            bool(
                session.exec(
                    select(PromoRedemption).where(PromoRedemption.user_id == user_id)
                ).first()
            ),
        ),
        (
            "routine_daily_completion",
            bool(
                session.exec(
                    select(RoutineDailyCompletion).where(
                        RoutineDailyCompletion.user_id == user_id
                    )
                ).first()
            ),
        ),
        (
            "coin_transactions",
            bool(
                session.exec(
                    select(CoinTransaction).where(CoinTransaction.user_id == user_id)
                ).first()
            ),
        ),
        (
            "skinprofile",
            bool(
                session.exec(
                    select(SkinProfile).where(SkinProfile.user_id == user_id)
                ).first()
            ),
        ),
        (
            "user_progress",
            bool(
                session.exec(
                    select(UserProgress).where(UserProgress.user_id == user_id)
                ).first()
            ),
        ),
        (
            "points_ledger",
            bool(
                session.exec(
                    select(PointsLedger).where(PointsLedger.user_id == user_id)
                ).first()
            ),
        ),
        (
            "points_balance",
            session.get(PointsBalance, user_id) is not None,
        ),
        (
            "reward_redemption",
            bool(
                session.exec(
                    select(RewardRedemption).where(
                        RewardRedemption.user_id == user_id
                    )
                ).first()
            ),
        ),
        (
            "paymentorder_still_linked",
            bool(
                session.exec(
                    select(PaymentOrder).where(PaymentOrder.user_id == user_id)
                ).first()
            ),
        ),
    ]
    leftover = [name for name, present in checks if present]
    if leftover:
        raise AssertionError(f"user {user_id} still has data in: {leftover}")
