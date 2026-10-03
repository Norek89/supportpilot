"""Billing: trial, Stripe checkout/portal (fake provider), signed webhooks, access and limits."""

import hashlib
import hmac
import json
import time
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from app.config import BillingProviderName, Settings
from app.modules.billing.plans import PLANS, Plan, PlanId
from tests.conftest import PASSWORD, Api
from tests.integration.test_inbox import setup  # noqa: F401
from tests.integration.test_users_and_platform import _create_superadmin
from tests.integration.test_widget import Visitor

SECRET = "whsec_test_secret"
ADMIN = "admin@muster.de"


def signed(event: dict[str, Any], secret: str = SECRET) -> tuple[bytes, dict[str, str]]:
    payload = json.dumps(event).encode()
    timestamp = int(time.time())
    signature = hmac.new(
        secret.encode(), f"{timestamp}.".encode() + payload, hashlib.sha256
    ).hexdigest()
    return payload, {"Stripe-Signature": f"t={timestamp},v1={signature}"}


def subscription_event(
    company_id: object,
    *,
    status: str = "active",
    price: str = "price_fake_business",
    event_type: str = "customer.subscription.updated",
    created: int | None = None,
    event_id: str | None = None,
    cancel_at_period_end: bool = False,
) -> dict[str, Any]:
    return {
        "id": event_id or f"evt_{uuid.uuid4().hex}",
        "object": "event",
        "type": event_type,
        "created": created or int(time.time()),
        "data": {
            "object": {
                "id": "sub_123",
                "object": "subscription",
                "customer": "cus_123",
                "status": status,
                "cancel_at_period_end": cancel_at_period_end,
                "metadata": {"company_id": str(company_id)},
                "items": {
                    "data": [
                        {
                            "price": {"id": price},
                            "current_period_end": int(time.time()) + 30 * 86400,
                        }
                    ]
                },
            }
        },
    }


async def webhook(api: Api, event: dict[str, Any], secret: str = SECRET):  # type: ignore[no-untyped-def]
    payload, headers = signed(event, secret)
    return await api.client.post("/api/v1/billing/webhook", content=payload, headers=headers)


async def _company_id(owner_engine: AsyncEngine) -> object:
    async with owner_engine.connect() as conn:
        return (await conn.execute(text("SELECT id FROM companies"))).scalar_one()


async def _sql(owner_engine: AsyncEngine, sql: str) -> None:
    async with owner_engine.begin() as conn:
        await conn.execute(text(sql))


def _visitor(app_client: AsyncClient) -> Visitor:
    return Visitor(AsyncClient(transport=app_client._transport, base_url="http://testserver"))


# --- trial and status -------------------------------------------------------------------


async def test_registration_starts_a_trial(api: Api) -> None:
    await api.register_and_verify(ADMIN)
    await api.login(ADMIN)
    data = (await api.get("/api/v1/billing")).json()
    assert data["enabled"] is True
    assert data["plan"] == "trial"
    assert data["status"] == "trialing"
    assert data["active"] is True
    trial_end = datetime.fromisoformat(data["trial_ends_at"])
    assert timedelta(days=13, hours=23) < trial_end - datetime.now(UTC) <= timedelta(days=14)
    assert data["limits"] == {"conversations_per_month": 2000, "documents": 100, "users": 10}
    assert data["usage"] == {"conversations_this_month": 0, "documents": 0, "users": 1}
    assert [p["id"] for p in data["plans"]] == ["starter", "business", "pro"]
    assert data["has_billing_account"] is False


async def test_billing_disabled_means_unlimited(
    api: Api, settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "billing_provider", BillingProviderName.NONE)
    await api.register_and_verify(ADMIN)
    await api.login(ADMIN)
    data = (await api.get("/api/v1/billing")).json()
    assert data["enabled"] is False
    assert data["plan"] == "unlimited"
    assert data["active"] is True
    assert data["limits"] == {"conversations_per_month": None, "documents": None, "users": None}


# --- checkout, webhook, portal ----------------------------------------------------------


async def test_checkout_webhook_and_portal(
    setup: tuple[Api, Api, str],  # noqa: F811
    owner_engine: AsyncEngine,
) -> None:
    admin, operator, _ = setup
    company_id = await _company_id(owner_engine)

    # Only admins may book; trial and unknown plans cannot be booked.
    assert (
        await operator.post("/api/v1/billing/checkout", {"plan": "business"})
    ).status_code == 403
    response = await admin.post("/api/v1/billing/checkout", {"plan": "trial"})
    assert response.json()["error"]["code"] == "plan_unavailable"
    assert (await admin.post("/api/v1/billing/portal")).json()["error"]["code"] == (
        "no_billing_account"
    )

    response = await admin.post("/api/v1/billing/checkout", {"plan": "business"})
    assert response.status_code == 200, response.text
    assert "checkout=fake" in response.json()["url"]
    assert (await admin.get("/api/v1/billing")).json()["has_billing_account"] is True

    # Stripe confirms the payment.
    completed = {
        "id": "evt_checkout",
        "object": "event",
        "type": "checkout.session.completed",
        "created": int(time.time()),
        "data": {
            "object": {
                "object": "checkout.session",
                "client_reference_id": str(company_id),
                "customer": "cus_123",
                "subscription": "sub_123",
            }
        },
    }
    assert (await webhook(admin, completed)).json() == {"received": True, "processed": True}
    assert (await webhook(admin, subscription_event(company_id))).status_code == 200

    data = (await admin.get("/api/v1/billing")).json()
    assert data["plan"] == "business"
    assert data["status"] == "active"
    assert data["current_period_end"] is not None

    # Further plan changes go through the customer portal.
    response = await admin.post("/api/v1/billing/checkout", {"plan": "pro"})
    assert response.json()["error"]["code"] == "already_subscribed"
    response = await admin.post("/api/v1/billing/portal")
    assert "portal=fake" in response.json()["url"]

    async with owner_engine.connect() as conn:
        actions: list[str] = list(
            (
                await conn.execute(
                    text("SELECT action FROM audit_logs WHERE action LIKE 'billing.%'")
                )
            ).scalars()
        )
    assert "billing.checkout_started" in actions
    assert "billing.subscription_changed" in actions


async def test_webhook_rejects_invalid_signatures(api: Api, owner_engine: AsyncEngine) -> None:
    await api.register_and_verify(ADMIN)
    company_id = await _company_id(owner_engine)
    event = subscription_event(company_id)
    response = await webhook(api, event, secret="whsec_wrong")
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "invalid_signature"
    payload, _ = signed(event)
    response = await api.client.post("/api/v1/billing/webhook", content=payload)
    assert response.status_code == 400
    # Replayed signature with an old timestamp.
    old = int(time.time()) - 3600
    sig = hmac.new(SECRET.encode(), f"{old}.".encode() + payload, hashlib.sha256).hexdigest()
    response = await api.client.post(
        "/api/v1/billing/webhook",
        content=payload,
        headers={"Stripe-Signature": f"t={old},v1={sig}"},
    )
    assert response.status_code == 400
    async with owner_engine.connect() as conn:
        plan: str = (await conn.execute(text("SELECT plan FROM subscriptions"))).scalar_one()
    assert plan == "trial"


async def test_webhook_is_idempotent_and_ignores_stale_events(
    api: Api, owner_engine: AsyncEngine
) -> None:
    await api.register_and_verify(ADMIN)
    await api.login(ADMIN)
    company_id = await _company_id(owner_engine)
    now = int(time.time())

    event = subscription_event(company_id, event_id="evt_same", created=now)
    assert (await webhook(api, event)).json()["processed"] is True
    assert (await webhook(api, event)).json()["processed"] is False

    # An older event (pro) arriving after the newer one (business) is ignored.
    stale = subscription_event(company_id, price="price_fake_pro", created=now - 60)
    assert (await webhook(api, stale)).json()["processed"] is True
    assert (await api.get("/api/v1/billing")).json()["plan"] == "business"


async def test_unknown_price_does_not_change_the_plan(api: Api, owner_engine: AsyncEngine) -> None:
    await api.register_and_verify(ADMIN)
    await api.login(ADMIN)
    company_id = await _company_id(owner_engine)
    await webhook(api, subscription_event(company_id, price="price_unknown"))
    data = (await api.get("/api/v1/billing")).json()
    assert (data["plan"], data["status"]) == ("trial", "trialing")


# --- access -----------------------------------------------------------------------------


async def test_expired_trial_switches_off_chat_and_blocks_growth(
    setup: tuple[Api, Api, str],  # noqa: F811
    app_client: AsyncClient,
    owner_engine: AsyncEngine,
) -> None:
    admin, _, key = setup
    await _sql(owner_engine, "UPDATE subscriptions SET trial_ends_at = now() - interval '1 minute'")

    data = (await admin.get("/api/v1/billing")).json()
    assert (data["active"], data["reason"]) == (False, "trial_expired")
    assert (await _visitor(app_client).config(key)).status_code == 404
    response = await admin.upload("info.txt", b"Neue Informationen.")
    assert response.json()["error"]["code"] == "subscription_inactive"
    response = await admin.post("/api/v1/users", {"email": "neu@muster.de", "role": "operator"})
    assert response.json()["error"]["code"] == "subscription_inactive"
    # The app itself stays usable (e.g. export, choosing a plan).
    assert (await admin.get("/api/v1/knowledge/faq")).status_code == 200
    assert (await admin.get("/api/v1/company/export")).status_code == 200

    # Paying reactivates everything.
    company_id = await _company_id(owner_engine)
    await webhook(admin, subscription_event(company_id))
    visitor = _visitor(app_client)
    assert (await visitor.config(key)).status_code == 200


async def test_payment_overdue_keeps_service_during_grace_period(
    setup: tuple[Api, Api, str],  # noqa: F811
    app_client: AsyncClient,
    owner_engine: AsyncEngine,
) -> None:
    admin, _, key = setup
    company_id = await _company_id(owner_engine)
    await webhook(admin, subscription_event(company_id, status="past_due"))
    data = (await admin.get("/api/v1/billing")).json()
    assert (data["status"], data["active"]) == ("past_due", True)
    assert (await _visitor(app_client).config(key)).status_code == 200

    await _sql(owner_engine, "UPDATE subscriptions SET past_due_since = now() - interval '8 days'")
    data = (await admin.get("/api/v1/billing")).json()
    assert (data["active"], data["reason"]) == (False, "payment_overdue")
    assert (await _visitor(app_client).config(key)).status_code == 404


async def test_cancellation_ends_access(
    setup: tuple[Api, Api, str],  # noqa: F811
    owner_engine: AsyncEngine,
) -> None:
    admin, _, _ = setup
    company_id = await _company_id(owner_engine)
    await webhook(admin, subscription_event(company_id, cancel_at_period_end=True))
    assert (await admin.get("/api/v1/billing")).json()["cancel_at_period_end"] is True
    await webhook(
        admin,
        subscription_event(
            company_id,
            event_type="customer.subscription.deleted",
            status="canceled",
            created=int(time.time()) + 1,
        ),
    )
    data = (await admin.get("/api/v1/billing")).json()
    assert (data["status"], data["active"], data["reason"]) == ("canceled", False, "canceled")
    assert data["plan"] == "business"  # last booked plan is kept for reference


# --- limits -----------------------------------------------------------------------------


@pytest.fixture
def tiny_trial(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(PLANS, PlanId.TRIAL, Plan(PlanId.TRIAL, 1, 1, 2, 0))


async def test_document_and_user_limits(
    tiny_trial: None,
    setup: tuple[Api, Api, str],  # noqa: F811
) -> None:
    admin, _, _ = setup  # admin + operator = 2 users (limit 2)
    response = await admin.post("/api/v1/users", {"email": "dritte@muster.de", "role": "operator"})
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "plan_limit_users"

    assert (await admin.upload("eins.txt", b"Erstes Dokument.")).status_code == 201
    response = await admin.upload("zwei.txt", b"Zweites Dokument.")
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "plan_limit_documents"


async def test_monthly_conversation_limit_hands_over_to_the_team(
    tiny_trial: None,
    setup: tuple[Api, Api, str],  # noqa: F811
    app_client: AsyncClient,
    owner_engine: AsyncEngine,
) -> None:
    admin, _, key = setup
    first = _visitor(app_client)
    await first.start(key)
    items = (await first.say("Wie lange dauert der Versand?")).json()["items"]
    assert items[-1]["sender"] == "bot"

    second = _visitor(app_client)
    await second.start(key)
    items = (await second.say("Wie lange dauert der Versand?")).json()["items"]
    assert items[-1]["sender"] == "system"
    assert items[-1]["handover"] is True
    [ticket] = (await admin.get("/api/v1/tickets")).json()["items"]
    assert ticket["reason"] == "plan_limit"
    # Not a knowledge gap: the knowledge exists, only the plan is used up.
    async with owner_engine.connect() as conn:
        gaps: int = (await conn.execute(text("SELECT count(*) FROM knowledge_gaps"))).scalar_one()
    assert gaps == 0

    # The first conversation keeps its assistant.
    items = (await first.say("Wie lange dauert der Versand?")).json()["items"]
    assert items[-1]["sender"] == "bot"
    usage = (await admin.get("/api/v1/billing")).json()["usage"]
    assert usage["conversations_this_month"] == 2


async def test_platform_overview_shows_plans_and_revenue(
    api: Api, second_browser: Api, owner_engine: AsyncEngine
) -> None:
    await api.register_and_verify(ADMIN)
    company_id = await _company_id(owner_engine)
    await webhook(api, subscription_event(company_id, price="price_fake_pro"))
    await _create_superadmin(owner_engine)
    platform = second_browser
    response = await platform.post(
        "/api/v1/platform/auth/login", {"email": "root@plattform.de", "password": PASSWORD}
    )
    assert response.status_code == 200
    overview = (await platform.get("/api/v1/platform/overview")).json()
    assert overview["mrr_cents"] == PLANS[PlanId.PRO].monthly_price_cents
    [company] = (await platform.get("/api/v1/platform/companies")).json()["items"]
    assert (company["plan"], company["subscription_status"]) == ("pro", "active")
