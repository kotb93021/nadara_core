"""DELETE /api/v1/account — purge, de-identify payments, invalidate tokens."""

from __future__ import annotations

from datetime import date, datetime

from sqlmodel import select

from lib.services.user_data_purge import assert_user_fully_purged
from models import (
    ChatMessage,
    CoinTransaction,
    FaceScan,
    FeatureUsage,
    MenstrualCycle,
    PaymentOrder,
    PromoRedemption,
    RoutineDailyCompletion,
    ScanHistory,
    SkinProfile,
    User,
    UserLatestRoutine,
    UserProgress,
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


def _seed_user_data(session, user_id: int) -> None:
    session.add(
        ChatMessage(
            user_id=user_id, role="user", text="hi", source="home"
        )
    )
    session.add(
        UserLatestRoutine(
            user_id=user_id,
            kind="owned_products",
            morning_steps=["wash"],
            night_steps=["cream"],
            product_names=["Prod"],
        )
    )
    session.add(
        ScanHistory(
            user_id=user_id,
            ingredients_text="Aqua",
            compatibility_score=0.8,
            safety_score=8,
        )
    )
    session.add(
        FaceScan(
            user_id=user_id,
            acne_score=5,
            overall_score=5,
            summary="s",
        )
    )
    session.add(
        FeatureUsage(
            user_id=user_id,
            feature_key="ai_chat",
            period_key="2026-10-22",
            count=2,
        )
    )
    session.add(PromoRedemption(user_id=user_id, code="BETA"))
    session.add(
        RoutineDailyCompletion(
            user_id=user_id,
            completion_date=date(2026, 10, 22),
            morning_completed=True,
        )
    )
    session.add(
        CoinTransaction(user_id=user_id, action_type="product_scan", coins_earned=5)
    )
    session.add(UserProgress(user_id=user_id, coins_balance=5))
    session.add(
        PaymentOrder(
            user_id=user_id,
            merchant_order_id=f"mo-{user_id}-1",
            plan_type="standard",
            billing_period="monthly",
            amount_cents=9999,
            currency="EGP",
            status="paid",
            paymob_transaction_id=f"txn-{user_id}",
            paid_at=datetime.utcnow(),
        )
    )
    session.commit()


def test_delete_account_purges_all_personal_rows(client, session):
    email = "del.full@example.com"
    register_user(client, email=email, password=PASSWORD)
    set_tier(session, email=email, tier="standard")
    token = login_user(client, email=email, password=PASSWORD)
    create_profile(client, token)
    user = user_by_email(session, email)
    uid = user.user_id or 0
    other_email = "del.other@example.com"
    register_user(client, email=other_email, password=PASSWORD)
    other = user_by_email(session, other_email)
    other_id = other.user_id or 0
    _seed_user_data(session, uid)
    session.add(
        ChatMessage(
            user_id=other_id, role="user", text="keep", source="home"
        )
    )
    session.commit()

    response = client.request(
        "DELETE",
        "/api/v1/account",
        headers=auth_header(token),
        json={"password": PASSWORD, "confirm": True},
    )
    assert response.status_code == 204, response.text

    assert_user_fully_purged(session, uid)

    # Payments retained but de-identified (no user_id; merchant id scrubbed).
    orders = session.exec(
        select(PaymentOrder).where(PaymentOrder.paymob_transaction_id == f"txn-{uid}")
    ).all()
    assert len(orders) == 1
    assert orders[0].user_id is None
    assert orders[0].amount_cents == 9999
    assert orders[0].merchant_order_id.startswith("deleted_")
    assert f"sera_{uid}_" not in orders[0].merchant_order_id
    assert f"mo-{uid}" not in orders[0].merchant_order_id

    # Other user untouched.
    assert session.get(User, other_id) is not None
    kept = session.exec(
        select(ChatMessage).where(ChatMessage.user_id == other_id)
    ).all()
    assert len(kept) == 1 and kept[0].text == "keep"


def test_delete_account_invalidates_token(client, session):
    email = "del.token@example.com"
    register_user(client, email=email, password=PASSWORD)
    token = login_user(client, email=email, password=PASSWORD)
    create_profile(client, token)

    assert (
        client.request(
            "DELETE",
            "/api/v1/account",
            headers=auth_header(token),
            json={"password": PASSWORD, "confirm": True},
        ).status_code
        == 204
    )

    # Other authenticated routes reject the old token.
    profile = client.get("/profile", headers=auth_header(token))
    assert profile.status_code == 401


def test_delete_account_idempotent(client, session):
    email = "del.idem@example.com"
    register_user(client, email=email, password=PASSWORD)
    token = login_user(client, email=email, password=PASSWORD)

    first = client.request(
        "DELETE",
        "/api/v1/account",
        headers=auth_header(token),
        json={"password": PASSWORD, "confirm": True},
    )
    assert first.status_code == 204

    second = client.request(
        "DELETE",
        "/api/v1/account",
        headers=auth_header(token),
        json={"password": PASSWORD, "confirm": True},
    )
    assert second.status_code == 204


def test_delete_account_unauthenticated(client):
    response = client.request(
        "DELETE",
        "/api/v1/account",
        json={"password": PASSWORD, "confirm": True},
    )
    assert response.status_code == 401


def test_delete_account_wrong_password(client, session):
    email = "del.badpw@example.com"
    register_user(client, email=email, password=PASSWORD)
    token = login_user(client, email=email, password=PASSWORD)
    user = user_by_email(session, email)
    uid = user.user_id or 0

    response = client.request(
        "DELETE",
        "/api/v1/account",
        headers=auth_header(token),
        json={"password": "WrongPass1!", "confirm": True},
    )
    assert response.status_code == 403
    assert session.get(User, uid) is not None


def test_delete_account_requires_confirm(client, session):
    email = "del.noconfirm@example.com"
    register_user(client, email=email, password=PASSWORD)
    token = login_user(client, email=email, password=PASSWORD)
    response = client.request(
        "DELETE",
        "/api/v1/account",
        headers=auth_header(token),
        json={"password": PASSWORD, "confirm": False},
    )
    assert response.status_code == 422
    assert session.exec(select(User).where(User.email == email)).first() is not None


def test_delete_account_landing_page(client):
    response = client.get("/delete-account")
    assert response.status_code == 200
    body = response.text
    assert "حذف حسابكِ" in body or "Delete your account" in body
    assert "subscribe" not in body.lower()
    assert "pricing" not in body.lower()
    assert "paymob" not in body.lower()
    assert "support@ciloria.com" in body
