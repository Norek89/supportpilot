"""Payment provider behind a small interface (Stripe; a fake for tests and CI).

Card data never touches SupportPilot: customers pay on Stripe's hosted Checkout page and manage
their subscription in Stripe's Customer Portal.
"""

import uuid
from dataclasses import dataclass
from typing import Any, Protocol

import stripe

from app.config import BillingProviderName, Settings


class WebhookSignatureError(Exception):
    pass


@dataclass(frozen=True, slots=True)
class WebhookEvent:
    id: str
    type: str
    created: int
    data: dict[str, Any]


@dataclass(frozen=True, slots=True)
class CheckoutRequest:
    company_id: uuid.UUID
    customer_id: str
    price_id: str
    success_url: str
    cancel_url: str


class BillingProvider(Protocol):
    async def create_customer(self, company_id: uuid.UUID, name: str, email: str | None) -> str: ...
    async def create_checkout(self, request: CheckoutRequest) -> str: ...
    async def create_portal(self, customer_id: str, return_url: str) -> str: ...
    def parse_webhook(self, payload: bytes, signature: str | None) -> WebhookEvent: ...


def _parse(payload: bytes, signature: str | None, secret: str) -> WebhookEvent:
    """Verifies the Stripe-Signature header (HMAC, 5-minute tolerance) and parses the event."""
    try:
        event = stripe.Webhook.construct_event(payload, signature or "", secret)
    except (stripe.SignatureVerificationError, ValueError) as exc:
        raise WebhookSignatureError(str(exc)) from exc
    raw = event.to_dict()
    return WebhookEvent(
        id=str(raw["id"]),
        type=str(raw["type"]),
        created=int(raw["created"]),
        data=dict(raw["data"]["object"]),
    )


class StripeBillingProvider:
    def __init__(self, settings: Settings) -> None:
        assert settings.stripe_secret_key  # noqa: S101 - enforced by Settings
        assert settings.stripe_webhook_secret  # noqa: S101
        self._client = stripe.StripeClient(
            settings.stripe_secret_key.get_secret_value(), http_client=stripe.HTTPXClient()
        )
        self._webhook_secret = settings.stripe_webhook_secret.get_secret_value()

    async def create_customer(self, company_id: uuid.UUID, name: str, email: str | None) -> str:
        params: dict[str, Any] = {"name": name, "metadata": {"company_id": str(company_id)}}
        if email:
            params["email"] = email
        customer = await self._client.v1.customers.create_async(
            params,  # type: ignore[arg-type]
            {"idempotency_key": f"customer-{company_id}"},
        )
        return str(customer.id)

    async def create_checkout(self, request: CheckoutRequest) -> str:
        session = await self._client.v1.checkout.sessions.create_async(
            {
                "mode": "subscription",
                "customer": request.customer_id,
                "line_items": [{"price": request.price_id, "quantity": 1}],
                "client_reference_id": str(request.company_id),
                "subscription_data": {"metadata": {"company_id": str(request.company_id)}},
                "success_url": request.success_url,
                "cancel_url": request.cancel_url,
                "locale": "de",
                "allow_promotion_codes": True,
                "billing_address_collection": "required",
                "tax_id_collection": {"enabled": True},
                "customer_update": {"address": "auto", "name": "auto"},
            }
        )
        if not session.url:
            raise RuntimeError("Stripe returned no checkout URL")
        return str(session.url)

    async def create_portal(self, customer_id: str, return_url: str) -> str:
        session = await self._client.v1.billing_portal.sessions.create_async(
            {"customer": customer_id, "return_url": return_url, "locale": "de"}
        )
        return str(session.url)

    def parse_webhook(self, payload: bytes, signature: str | None) -> WebhookEvent:
        return _parse(payload, signature, self._webhook_secret)


class FakeBillingProvider:
    """No network calls: deterministic IDs and URLs back into the app (tests, CI, demos)."""

    def __init__(self, settings: Settings) -> None:
        assert settings.stripe_webhook_secret  # noqa: S101 - enforced by Settings
        self._webhook_secret = settings.stripe_webhook_secret.get_secret_value()
        self._base = settings.frontend_url.rstrip("/")
        self.checkouts: list[CheckoutRequest] = []

    async def create_customer(self, company_id: uuid.UUID, name: str, email: str | None) -> str:
        return f"cus_fake_{company_id.hex[:16]}"

    async def create_checkout(self, request: CheckoutRequest) -> str:
        self.checkouts.append(request)
        return f"{self._base}/billing?checkout=fake&price={request.price_id}"

    async def create_portal(self, customer_id: str, return_url: str) -> str:
        return f"{self._base}/billing?portal=fake"

    def parse_webhook(self, payload: bytes, signature: str | None) -> WebhookEvent:
        return _parse(payload, signature, self._webhook_secret)


_provider: BillingProvider | None = None


def init_billing(settings: Settings, provider: BillingProvider | None = None) -> None:
    global _provider
    if provider is not None:
        _provider = provider
    elif settings.billing_provider == BillingProviderName.STRIPE:
        _provider = StripeBillingProvider(settings)
    elif settings.billing_provider == BillingProviderName.FAKE:
        _provider = FakeBillingProvider(settings)
    else:
        _provider = None


def get_billing_provider() -> BillingProvider | None:
    """None when billing is disabled (BILLING_PROVIDER=none)."""
    return _provider
