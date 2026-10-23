"""Paymob payment path: abandon, decline, duplicate webhook — evidence tests."""

from __future__ import annotations

import hashlib
import hmac
from datetime import datetime, timezone

import pytest
from sqlmodel import select

from lib.services.paymob_service import paymob_service
from models import PaymentOrder, User
from tests.helpers import auth_header, login_user, register_user, user_by_email

TEST_HMAC_SECRET = "ciloria-paymob-test-hmac-secret"


def _sign_callback(obj: dict) -> str:
    """Mirror PaymobService.verify_hmac concatenation (SHA-512)."""
    source = obj.get("source_data") or {}
    order = obj.get("order") or {}

    def _s(value) -> str:
        if isinstance(value, bool):
            return "true" if value else "false"
        if value is None:
            return ""
        text = str(value).strip().lower()
        if text in {"true", "false"}:
            return text
        return str(value)

    concatenated = "".join(
        [
            _s(obj.get("amount_cents")),
            _s(obj.get("created_at")),
            _s(obj.get("currency")),
            _s(obj.get("error_occured")),
            _s(obj.get("has_parent_transaction")),
            _s(obj.get("id")),
            _s(obj.get("integration_id")),
            _s(obj.get("is_3d_secure")),
            _s(obj.get("is_auth")),
            _s(obj.get("is_capture")),
            _s(obj.get("is_refunded")),
            _s(obj.get("is_standalone_payment")),
            _s(obj.get("is_voided")),
            _s(order.get("id")),
            _s(obj.get("owner")),
            _s(obj.get("pending")),
            _s(source.get("pan")),
            _s(source.get("sub_type")),
            _s(source.get("type")),
            _s(obj.get("success")),
        ]
    )
    return hmac.new(
        TEST_HMAC_SECRET.encode("utf-8"),
        concatenated.encode("utf-8"),
        hashlib.sha512,
    ).hexdigest()


def _sign_redirect(query: dict) -> str:
    def _s(value) -> str:
        if isinstance(value, bool):
            return "true" if value else "false"
        if value is None:
            return ""
        text = str(value).strip().lower()
        if text in {"true", "false"}:
            return text
        return str(value)

    order_value = query.get("order") or query.get("order_id")
    concatenated = "".join(
        [
            _s(query.get("amount_cents")),
            _s(query.get("created_at")),
            _s(query.get("currency")),
            _s(query.get("error_occured")),
            _s(query.get("has_parent_transaction")),
            _s(query.get("id")),
            _s(query.get("integration_id")),
            _s(query.get("is_3d_secure")),
            _s(query.get("is_auth")),
            _s(query.get("is_capture")),
            _s(query.get("is_refunded")),
            _s(query.get("is_standalone_payment")),
            _s(query.get("is_voided")),
            _s(order_value),
            _s(query.get("owner")),
            _s(query.get("pending")),
            _s(query.get("source_data_pan")),
            _s(query.get("source_data_sub_type")),
            _s(query.get("source_data_type")),
            _s(query.get("success")),
        ]
    )
    return hmac.new(
        TEST_HMAC_SECRET.encode("utf-8"),
        concatenated.encode("utf-8"),
        hashlib.sha512,
    ).hexdigest()


@pytest.fixture(autouse=True)
def _paymob_hmac(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(
        paymob_service.settings, "paymob_hmac_secret", TEST_HMAC_SECRET
    )


def _callback_obj(
    *,
    merchant_order_id: str,
    amount_cents: int,
    transaction_id: str = "900001",
    success: bool = True,
    pending: bool = False,
) -> dict:
    return {
        "id": transaction_id,
        "amount_cents": amount_cents,
        "created_at": "2026-10-22T20:00:00",
        "currency": "EGP",
        "error_occured": False,
        "has_parent_transaction": False,
        "integration_id": 1,
        "is_3d_secure": False,
        "is_auth": False,
        "is_capture": False,
        "is_refunded": False,
        "is_standalone_payment": True,
        "is_voided": False,
        "owner": 1,
        "pending": pending,
        "success": success,
        "order": {"id": 555, "merchant_order_id": merchant_order_id},
        "source_data": {"pan": "1234", "sub_type": "MasterCard", "type": "card"},
    }


def _post_webhook(client, obj: dict):
    digest = _sign_callback(obj)
    return client.post(
        f"/api/v1/payments/paymob-callback?hmac={digest}",
        json={"obj": obj, "type": "TRANSACTION"},
    )


def _seed_pending_via_checkout(client, monkeypatch, *, email: str, plan: str = "standard"):
    register_user(client, email=email)
    token = login_user(client, email=email)
    merchant_order_id = f"sera_test_{email.split('@')[0]}_std"

    def _fake_checkout(**kwargs):
        return {
            "iframe_url": "https://accept.paymob.com/api/acceptance/iframes/1?payment_token=tok",
            "payment_token": "tok",
            "order_id": 4242,
            "merchant_order_id": merchant_order_id,
            "amount_cents": 9999,
            "currency": "EGP",
            "plan_type": plan,
            "billing_period": "monthly",
        }

    monkeypatch.setattr(paymob_service, "create_checkout", _fake_checkout)
    response = client.post(
        "/api/v1/payments/create-checkout",
        headers=auth_header(token),
        json={"plan_type": plan, "billing_period": "monthly", "payment_method": "card"},
    )
    assert response.status_code == 200, response.text
    return token, merchant_order_id, 9999


def test_abandon_checkout_leaves_pending_no_upgrade(client, session, monkeypatch):
    """Q1: start payment then leave — order pending, tier stays free."""
    email = "pay.abandon@example.com"
    token, merchant_order_id, _ = _seed_pending_via_checkout(
        client, monkeypatch, email=email
    )

    user = user_by_email(session, email)
    assert user.subscription_tier == "free"
    assert user.is_premium is False
    assert user.subscription_expires_at is None

    order = session.exec(
        select(PaymentOrder).where(
            PaymentOrder.merchant_order_id == merchant_order_id
        )
    ).first()
    assert order is not None
    assert order.status == "pending"
    assert order.user_id == user.user_id

    # Browser return with success=true must NEVER activate (no webhook).
    query = {
        "amount_cents": "9999",
        "created_at": "2026-10-22T20:00:00",
        "currency": "EGP",
        "error_occured": "false",
        "has_parent_transaction": "false",
        "id": "800001",
        "integration_id": "1",
        "is_3d_secure": "false",
        "is_auth": "false",
        "is_capture": "false",
        "is_refunded": "false",
        "is_standalone_payment": "true",
        "is_voided": "false",
        "order": "555",
        "owner": "1",
        "pending": "false",
        "source_data_pan": "1234",
        "source_data_sub_type": "MasterCard",
        "source_data_type": "card",
        "success": "true",
        "merchant_order_id": merchant_order_id,
    }
    query["hmac"] = _sign_redirect(query)
    ret = client.get("/api/v1/payments/return", params=query)
    assert ret.status_code == 200
    assert "جاري تأكيد" in ret.text or "تم استلام" in ret.text

    session.refresh(user)
    session.refresh(order)
    assert user.subscription_tier == "free"
    assert user.is_premium is False
    assert order.status == "pending"

    status = client.get(
        "/api/v1/payments/subscription-status",
        headers=auth_header(token),
    )
    assert status.status_code == 200
    assert status.json()["subscription_tier"] == "free"
    assert status.json()["is_premium"] is False


def test_declined_card_webhook_does_not_activate(client, session, monkeypatch):
    """Q2: success=false webhook → no upgrade; order stays pending."""
    email = "pay.decline@example.com"
    token, merchant_order_id, amount = _seed_pending_via_checkout(
        client, monkeypatch, email=email
    )

    obj = _callback_obj(
        merchant_order_id=merchant_order_id,
        amount_cents=amount,
        transaction_id="900010",
        success=False,
        pending=False,
    )
    response = _post_webhook(client, obj)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["activated"] is False
    assert body["reason"] == "payment_not_successful"

    user = user_by_email(session, email)
    order = session.exec(
        select(PaymentOrder).where(
            PaymentOrder.merchant_order_id == merchant_order_id
        )
    ).first()
    assert user.subscription_tier == "free"
    assert user.is_premium is False
    assert order.status == "pending"

    # Mobile UX evidence is asserted via static strings in the canvas;
    # API return page also shows a clear failure message.
    query = {
        "amount_cents": str(amount),
        "created_at": "2026-10-22T20:00:00",
        "currency": "EGP",
        "error_occured": "false",
        "has_parent_transaction": "false",
        "id": "900010",
        "integration_id": "1",
        "is_3d_secure": "false",
        "is_auth": "false",
        "is_capture": "false",
        "is_refunded": "false",
        "is_standalone_payment": "true",
        "is_voided": "false",
        "order": "555",
        "owner": "1",
        "pending": "false",
        "source_data_pan": "1234",
        "source_data_sub_type": "MasterCard",
        "source_data_type": "card",
        "success": "false",
        "merchant_order_id": merchant_order_id,
    }
    query["hmac"] = _sign_redirect(query)
    ret = client.get("/api/v1/payments/return", params=query)
    assert ret.status_code == 200
    assert "لم تكتمل عملية الدفع" in ret.text


def test_duplicate_webhook_is_idempotent(client, session, monkeypatch):
    """Q3: same successful webhook twice → one activation, no double extend."""
    email = "pay.replay@example.com"
    token, merchant_order_id, amount = _seed_pending_via_checkout(
        client, monkeypatch, email=email, plan="vip"
    )

    obj = _callback_obj(
        merchant_order_id=merchant_order_id,
        amount_cents=amount,
        transaction_id="900020",
        success=True,
    )
    first = _post_webhook(client, obj)
    assert first.status_code == 200, first.text
    assert first.json()["activated"] is True
    assert first.json()["subscription_tier"] == "vip"

    user = user_by_email(session, email)
    expires_after_first = user.subscription_expires_at
    assert user.is_premium is True
    assert user.subscription_tier == "vip"
    assert expires_after_first is not None

    order = session.exec(
        select(PaymentOrder).where(
            PaymentOrder.merchant_order_id == merchant_order_id
        )
    ).first()
    assert order.status == "paid"
    assert order.paymob_transaction_id == "900020"

    second = _post_webhook(client, obj)
    assert second.status_code == 200, second.text
    assert second.json()["activated"] is False
    assert second.json()["reason"] == "already_processed"

    session.refresh(user)
    session.refresh(order)
    assert user.subscription_tier == "vip"
    assert user.subscription_expires_at == expires_after_first
    assert order.status == "paid"

    # Cross-order replay with same transaction_id must not activate another order.
    other_merchant = "sera_test_other_pending"
    session.add(
        PaymentOrder(
            user_id=user.user_id,
            merchant_order_id=other_merchant,
            paymob_order_id="999",
            plan_type="vip",
            billing_period="monthly",
            amount_cents=amount,
            currency="EGP",
            status="pending",
        )
    )
    session.commit()

    obj2 = _callback_obj(
        merchant_order_id=other_merchant,
        amount_cents=amount,
        transaction_id="900020",  # same txn
        success=True,
    )
    third = _post_webhook(client, obj2)
    assert third.status_code == 200
    assert third.json()["activated"] is False
    assert third.json()["reason"] == "already_processed"

    other = session.exec(
        select(PaymentOrder).where(
            PaymentOrder.merchant_order_id == other_merchant
        )
    ).first()
    assert other.status == "pending"

    status = client.get(
        "/api/v1/payments/subscription-status",
        headers=auth_header(token),
    )
    assert status.json()["subscription_tier"] == "vip"


def test_webhook_without_hmac_rejected(client, session, monkeypatch):
    email = "pay.nohmac@example.com"
    _, merchant_order_id, amount = _seed_pending_via_checkout(
        client, monkeypatch, email=email
    )
    obj = _callback_obj(
        merchant_order_id=merchant_order_id,
        amount_cents=amount,
        success=True,
    )
    response = client.post(
        "/api/v1/payments/paymob-callback",
        json={"obj": obj},
    )
    assert response.status_code == 401
    user = user_by_email(session, email)
    assert user.subscription_tier == "free"
