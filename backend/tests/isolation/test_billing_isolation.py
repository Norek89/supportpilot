"""Billing never mixes companies: status, usage, limits, checkout and webhooks."""

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from tests.conftest import Api
from tests.integration.test_billing import subscription_event, webhook
from tests.isolation.conftest import Tenants


async def _plans(owner_engine: AsyncEngine) -> dict[object, tuple[str, str]]:
    async with owner_engine.connect() as conn:
        rows = await conn.execute(text("SELECT company_id, plan, status FROM subscriptions"))
        return {company: (plan, status) for company, plan, status in rows}


async def test_status_and_usage_only_count_own_company(tenants: Tenants, api: Api) -> None:
    await api.login("admin@firma-a.de")
    usage = (await api.get("/api/v1/billing")).json()["usage"]
    # Each company has 1 conversation, 1 document and 2 users; B's must not be counted.
    assert usage == {"conversations_this_month": 1, "documents": 1, "users": 2}


async def test_webhook_for_b_changes_only_b(
    tenants: Tenants, api: Api, owner_engine: AsyncEngine
) -> None:
    await webhook(api, subscription_event(tenants.b, price="price_fake_pro"))
    plans = await _plans(owner_engine)
    assert plans[tenants.b] == ("pro", "active")
    assert plans[tenants.a] == ("trial", "trialing")


async def test_checkout_of_a_never_touches_b(
    tenants: Tenants, api: Api, owner_engine: AsyncEngine
) -> None:
    await api.login("admin@firma-a.de")
    assert (await api.post("/api/v1/billing/checkout", {"plan": "starter"})).status_code == 200
    async with owner_engine.connect() as conn:
        customers: dict[object, str | None] = dict(
            (
                await conn.execute(text("SELECT company_id, stripe_customer_id FROM subscriptions"))
            ).all()
        )
    assert customers[tenants.a] is not None
    assert customers[tenants.b] is None
    # A cannot open a portal for B's account (there is no way to address it).
    assert (await api.post("/api/v1/billing/portal")).status_code == 200


async def test_inactive_b_does_not_affect_a(
    tenants: Tenants, api: Api, owner_engine: AsyncEngine
) -> None:
    async with owner_engine.begin() as conn:
        await conn.execute(
            text(
                "UPDATE subscriptions SET trial_ends_at = now() - interval '1 minute' "
                "WHERE company_id = :b"
            ),
            {"b": tenants.b},
        )
    await api.login("admin@firma-a.de")
    assert (await api.get("/api/v1/billing")).json()["active"] is True
    assert (await api.upload("neu.txt", b"Neues Wissen von Firma A.")).status_code == 201
