"""Paymob Accept API (test/live) — auth → order → payment key → iframe."""

from __future__ import annotations

import hashlib
import hmac
import logging
from typing import Any

import httpx
from pydantic_settings import BaseSettings, SettingsConfigDict

logger = logging.getLogger(__name__)


class PaymobSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        # Some local .env files are not UTF-8; latin-1 reads any byte sequence.
        env_file_encoding="latin-1",
        extra="ignore",
    )

    paymob_api_key: str = ""
    paymob_integration_id_cards: str = ""
    paymob_integration_id_wallets: str = ""
    paymob_iframe_id: str = ""
    paymob_hmac_secret: str = ""
    paymob_currency: str = "EGP"
    paymob_base_url: str = "https://accept.paymob.com"
    # Amounts in cents (piasters). Discounted EG matrix: 99.99 / 199.99 EGP.
    paymob_amount_standard_cents: int = 9999
    paymob_amount_vip_cents: int = 19999
    paymob_amount_standard_yearly_cents: int = 119988  # 99.99 * 12
    paymob_amount_vip_yearly_cents: int = 239988  # 199.99 * 12
    # Legacy env aliases
    paymob_amount_luxury_cents: int = 19999
    paymob_amount_luxury_yearly_cents: int = 239988
    # Public app callback base used for redirection_url (optional)
    public_api_base_url: str = "https://nadara-core-production.up.railway.app"


paymob_settings = PaymobSettings()


class PaymobServiceError(Exception):
    """Raised when Paymob API calls fail."""


def _require_configured() -> None:
    missing = []
    if not paymob_settings.paymob_api_key.strip():
        missing.append("PAYMOB_API_KEY")
    if not str(paymob_settings.paymob_integration_id_cards).strip():
        missing.append("PAYMOB_INTEGRATION_ID_CARDS")
    if not str(paymob_settings.paymob_iframe_id).strip():
        missing.append("PAYMOB_IFRAME_ID")
    if missing:
        raise PaymobServiceError(
            "Paymob is not configured. Missing: " + ", ".join(missing)
        )


def plan_amount_cents(plan_type: str, billing_period: str = "monthly") -> int:
    plan = plan_type.strip().lower()
    period = billing_period.strip().lower()
    yearly = period in {"yearly", "year", "annual"}
    if plan in {"vip", "luxury", "gold", "premium"}:
        vip_yearly = (
            paymob_settings.paymob_amount_vip_yearly_cents
            or paymob_settings.paymob_amount_luxury_yearly_cents
        )
        vip_monthly = (
            paymob_settings.paymob_amount_vip_cents
            or paymob_settings.paymob_amount_luxury_cents
        )
        return vip_yearly if yearly else vip_monthly
    if plan in {"standard", "basic"}:
        return (
            paymob_settings.paymob_amount_standard_yearly_cents
            if yearly
            else paymob_settings.paymob_amount_standard_cents
        )
    raise PaymobServiceError(f"Unsupported plan_type: {plan_type}")


def normalize_plan_type(plan_type: str) -> str:
    plan = plan_type.strip().lower()
    if plan in {"vip", "luxury", "gold", "premium"}:
        return "vip"
    if plan in {"standard", "basic"}:
        return "standard"
    raise PaymobServiceError(f"Unsupported plan_type: {plan_type}")


class PaymobService:
    def __init__(self, settings: PaymobSettings | None = None) -> None:
        self.settings = settings or paymob_settings

    def _url(self, path: str) -> str:
        return f"{self.settings.paymob_base_url.rstrip('/')}/{path.lstrip('/')}"

    def authenticate(self) -> str:
        """Step 1: obtain auth token from Paymob."""
        _require_configured()
        response = httpx.post(
            self._url("/api/auth/tokens"),
            json={"api_key": self.settings.paymob_api_key},
            timeout=30.0,
        )
        if response.status_code >= 400:
            raise PaymobServiceError(f"Paymob auth failed: {response.text}")
        token = response.json().get("token")
        if not token:
            raise PaymobServiceError("Paymob auth response missing token.")
        return token

    def register_order(
        self,
        *,
        auth_token: str,
        amount_cents: int,
        merchant_order_id: str,
    ) -> int:
        """Step 2: register ecommerce order."""
        payload = {
            "auth_token": auth_token,
            "delivery_needed": False,
            "amount_cents": amount_cents,
            "currency": self.settings.paymob_currency,
            "merchant_order_id": merchant_order_id,
            "items": [],
        }
        response = httpx.post(
            self._url("/api/ecommerce/orders"),
            json=payload,
            timeout=30.0,
        )
        if response.status_code >= 400:
            raise PaymobServiceError(f"Paymob order failed: {response.text}")
        order_id = response.json().get("id")
        if order_id is None:
            raise PaymobServiceError("Paymob order response missing id.")
        return int(order_id)

    def fetch_merchant_order_id(self, paymob_order_id: int | str) -> str | None:
        """Resolve merchant_order_id from a Paymob order id (for redirect fallback)."""
        try:
            auth_token = self.authenticate()
            response = httpx.get(
                self._url(f"/api/ecommerce/orders/{paymob_order_id}"),
                params={"auth_token": auth_token},
                timeout=30.0,
            )
            if response.status_code >= 400:
                logger.warning(
                    "Paymob order lookup failed (%s): %s",
                    response.status_code,
                    response.text[:300],
                )
                return None
            data = response.json()
            merchant = data.get("merchant_order_id")
            return str(merchant) if merchant else None
        except Exception:
            logger.exception("Paymob order lookup error")
            return None

    def request_payment_key(
        self,
        *,
        auth_token: str,
        amount_cents: int,
        order_id: int,
        billing_data: dict[str, Any],
        integration_id: int | None = None,
    ) -> str:
        """Step 3: request payment key for iframe/wallet."""
        integration = integration_id or int(self.settings.paymob_integration_id_cards)
        redirection_url = (
            f"{self.settings.public_api_base_url.rstrip('/')}"
            "/api/v1/payments/return"
        )
        payload = {
            "auth_token": auth_token,
            "amount_cents": amount_cents,
            "expiration": 3600,
            "order_id": order_id,
            "billing_data": billing_data,
            "currency": self.settings.paymob_currency,
            "integration_id": integration,
            "lock_order_when_paid": True,
            # Transaction Response Callback — browser redirect after pay.
            "redirection_url": redirection_url,
        }
        response = httpx.post(
            self._url("/api/acceptance/payment_keys"),
            json=payload,
            timeout=30.0,
        )
        if response.status_code >= 400:
            raise PaymobServiceError(f"Paymob payment key failed: {response.text}")
        payment_token = response.json().get("token")
        if not payment_token:
            raise PaymobServiceError("Paymob payment key response missing token.")
        return payment_token

    def build_iframe_url(self, payment_token: str) -> str:
        iframe_id = str(self.settings.paymob_iframe_id).strip()
        return (
            f"{self.settings.paymob_base_url.rstrip('/')}"
            f"/api/acceptance/iframes/{iframe_id}?payment_token={payment_token}"
        )

    def create_checkout(
        self,
        *,
        user_id: int,
        plan_type: str,
        billing_period: str = "monthly",
        email: str = "customer@sera.app",
        full_name: str = "Sera User",
        phone: str = "01000000000",
        payment_method: str = "card",
    ) -> dict[str, Any]:
        """Full checkout: auth → order → payment key → iframe URL."""
        plan = normalize_plan_type(plan_type)
        amount_cents = plan_amount_cents(plan, billing_period)
        merchant_order_id = (
            f"sera_{user_id}_{plan}_{billing_period}_{int(__import__('time').time())}"
        )

        auth_token = self.authenticate()
        order_id = self.register_order(
            auth_token=auth_token,
            amount_cents=amount_cents,
            merchant_order_id=merchant_order_id,
        )

        first_name, *rest = (full_name or "Sera User").split(" ", 1)
        last_name = rest[0] if rest else "User"
        billing_data = {
            "apartment": "NA",
            "email": email or "customer@sera.app",
            "floor": "NA",
            "first_name": first_name[:50],
            "last_name": last_name[:50],
            "street": "NA",
            "building": "NA",
            "phone_number": phone or "01000000000",
            "shipping_method": "NA",
            "postal_code": "NA",
            "city": "Cairo",
            "country": "EG",
            "state": "NA",
        }

        integration_id = int(self.settings.paymob_integration_id_cards)
        if payment_method.lower() in {"wallet", "wallets"} and str(
            self.settings.paymob_integration_id_wallets
        ).strip():
            integration_id = int(self.settings.paymob_integration_id_wallets)

        payment_token = self.request_payment_key(
            auth_token=auth_token,
            amount_cents=amount_cents,
            order_id=order_id,
            billing_data=billing_data,
            integration_id=integration_id,
        )
        iframe_url = self.build_iframe_url(payment_token)

        return {
            "iframe_url": iframe_url,
            "payment_token": payment_token,
            "order_id": order_id,
            "merchant_order_id": merchant_order_id,
            "amount_cents": amount_cents,
            "currency": self.settings.paymob_currency,
            "plan_type": plan,
            "billing_period": billing_period,
        }

    @staticmethod
    def _hmac_bool_str(value: Any) -> str:
        if isinstance(value, bool):
            return "true" if value else "false"
        if value is None:
            return ""
        text = str(value).strip().lower()
        if text in {"true", "false"}:
            return text
        return str(value)

    def verify_hmac(self, obj: dict[str, Any], received_hmac: str) -> bool:
        """Verify Paymob transaction processed callback HMAC (SHA-512)."""
        secret = self.settings.paymob_hmac_secret.strip()
        if not secret:
            logger.warning("PAYMOB_HMAC_SECRET is empty — rejecting callback.")
            return False
        if not received_hmac:
            return False

        source = obj.get("source_data") or {}
        order = obj.get("order") or {}
        _s = self._hmac_bool_str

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
        digest = hmac.new(
            secret.encode("utf-8"),
            concatenated.encode("utf-8"),
            hashlib.sha512,
        ).hexdigest()
        return hmac.compare_digest(digest.lower(), received_hmac.lower())

    def verify_redirect_hmac(
        self,
        query: dict[str, Any],
        received_hmac: str,
    ) -> bool:
        """Verify Paymob Transaction Response Callback (GET redirect) HMAC."""
        secret = self.settings.paymob_hmac_secret.strip()
        if not secret or not received_hmac:
            return False

        _s = self._hmac_bool_str
        # Classic Accept uses `order`; newer docs may use `order_id`.
        order_value = query.get("order")
        if order_value is None or str(order_value).strip() == "":
            order_value = query.get("order_id")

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
        digest = hmac.new(
            secret.encode("utf-8"),
            concatenated.encode("utf-8"),
            hashlib.sha512,
        ).hexdigest()
        return hmac.compare_digest(digest.lower(), received_hmac.lower())


paymob_service = PaymobService()
