"""Plans and their limits (ADR 0015).

Prices shown here are for display and revenue estimates only; what customers pay is defined by
the Stripe price configured per plan (STRIPE_PRICE_*). Keep both in sync when changing prices.
"""

from dataclasses import dataclass
from enum import StrEnum

from app.config import Settings


class PlanId(StrEnum):
    TRIAL = "trial"
    STARTER = "starter"
    BUSINESS = "business"
    PRO = "pro"
    UNLIMITED = "unlimited"  # billing disabled (BILLING_PROVIDER=none)


@dataclass(frozen=True, slots=True)
class Plan:
    id: PlanId
    # Conversations answered by the assistant per calendar month; beyond it, humans answer.
    conversations_per_month: int | None
    documents: int | None
    users: int | None
    monthly_price_cents: int  # net, EUR


PLANS: dict[PlanId, Plan] = {
    PlanId.STARTER: Plan(PlanId.STARTER, 500, 25, 3, 4900),
    PlanId.BUSINESS: Plan(PlanId.BUSINESS, 2000, 100, 10, 14900),
    PlanId.PRO: Plan(PlanId.PRO, 10000, 500, 50, 34900),
}
# The trial offers the Business limits so companies can evaluate everything.
PLANS[PlanId.TRIAL] = Plan(PlanId.TRIAL, 2000, 100, 10, 0)
PLANS[PlanId.UNLIMITED] = Plan(PlanId.UNLIMITED, None, None, None, 0)

PAID_PLANS = (PlanId.STARTER, PlanId.BUSINESS, PlanId.PRO)


def price_ids(settings: Settings) -> dict[PlanId, str]:
    """Configured Stripe price per paid plan (only those that are set)."""
    configured = {
        PlanId.STARTER: settings.stripe_price_starter,
        PlanId.BUSINESS: settings.stripe_price_business,
        PlanId.PRO: settings.stripe_price_pro,
    }
    return {plan: price for plan, price in configured.items() if price}


def plan_for_price(settings: Settings, price_id: str | None) -> PlanId | None:
    for plan, price in price_ids(settings).items():
        if price == price_id:
            return plan
    return None
