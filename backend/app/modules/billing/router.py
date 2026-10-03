from datetime import datetime

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings, get_settings
from app.core.errors import AppError
from app.core.rate_limit import limit_by_ip
from app.db import TenantSession, get_platform_session, get_session
from app.modules.audit import service as audit
from app.modules.auth.deps import CurrentUser, require_company_admin, require_staff
from app.modules.billing.models import SubscriptionStatus
from app.modules.billing.plans import PAID_PLANS, PLANS, Plan, PlanId
from app.modules.billing.provider import (
    BillingProvider,
    WebhookSignatureError,
    get_billing_provider,
)
from app.modules.billing.service import (
    BillingDisabled,
    BillingService,
    billing_enabled,
    handle_webhook,
)

router = APIRouter(prefix="/billing", tags=["billing"])


class Limits(BaseModel):
    conversations_per_month: int | None
    documents: int | None
    users: int | None


class PlanOut(BaseModel):
    id: PlanId
    monthly_price_cents: int
    limits: Limits


class UsageOut(BaseModel):
    conversations_this_month: int
    documents: int
    users: int


class BillingOut(BaseModel):
    enabled: bool
    plan: PlanId
    status: SubscriptionStatus | None
    active: bool
    reason: str | None
    trial_ends_at: datetime | None
    current_period_end: datetime | None
    cancel_at_period_end: bool
    has_billing_account: bool
    limits: Limits
    usage: UsageOut
    plans: list[PlanOut]


class CheckoutIn(BaseModel):
    plan: PlanId


class RedirectOut(BaseModel):
    url: str


class InvalidSignature(AppError):
    code = "invalid_signature"
    message = "Invalid webhook signature"


def _limits(plan: Plan) -> Limits:
    return Limits(
        conversations_per_month=plan.conversations_per_month,
        documents=plan.documents,
        users=plan.users,
    )


def _provider() -> BillingProvider:
    provider = get_billing_provider()
    if provider is None:
        raise BillingDisabled()
    return provider


@router.get("", response_model=BillingOut)
async def billing_status(
    current: CurrentUser = Depends(require_staff),
    session: TenantSession = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> BillingOut:
    service = BillingService(session, settings)
    access = await service.access(current.company.id)
    sub = await service.subscription(current.company.id) if billing_enabled(settings) else None
    usage = await service.usage(current.company.id)
    return BillingOut(
        enabled=billing_enabled(settings),
        plan=access.plan.id,
        status=access.status,
        active=access.active,
        reason=access.reason,
        trial_ends_at=sub.trial_ends_at if sub else None,
        current_period_end=sub.current_period_end if sub else None,
        cancel_at_period_end=sub.cancel_at_period_end if sub else False,
        has_billing_account=bool(sub and sub.stripe_customer_id),
        limits=_limits(access.plan),
        usage=UsageOut(
            conversations_this_month=usage.conversations_this_month,
            documents=usage.documents,
            users=usage.users,
        ),
        plans=[
            PlanOut(
                id=plan,
                monthly_price_cents=PLANS[plan].monthly_price_cents,
                limits=_limits(PLANS[plan]),
            )
            for plan in PAID_PLANS
        ],
    )


@router.post("/checkout", response_model=RedirectOut)
async def start_checkout(
    data: CheckoutIn,
    current: CurrentUser = Depends(require_company_admin),
    session: TenantSession = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> RedirectOut:
    """Returns the URL of Stripe's hosted checkout page for the chosen plan."""
    provider = _provider()
    if data.plan not in PAID_PLANS:
        raise AppError("Plan cannot be booked", code="plan_unavailable")
    url = await BillingService(session, settings).checkout(
        provider, current.company.id, current.company.name, current.user.email, data.plan
    )
    audit.record(
        session,
        company_id=current.company.id,
        actor_user_id=current.user.id,
        action="billing.checkout_started",
        entity_type="company",
        entity_id=current.company.id,
        meta={"plan": data.plan.value},
    )
    await session.commit()
    return RedirectOut(url=url)


@router.post("/portal", response_model=RedirectOut)
async def open_portal(
    current: CurrentUser = Depends(require_company_admin),
    session: TenantSession = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> RedirectOut:
    """Stripe customer portal: invoices, payment method, plan change, cancellation."""
    provider = _provider()
    return RedirectOut(
        url=await BillingService(session, settings).portal(provider, current.company.id)
    )


@router.post(
    "/webhook",
    dependencies=[Depends(limit_by_ip("billing_webhook", limit=600, window_seconds=60))],
)
async def stripe_webhook(
    request: Request,
    session: AsyncSession = Depends(get_platform_session),
    settings: Settings = Depends(get_settings),
) -> dict[str, bool]:
    """Stripe → SupportPilot. Public, authenticated by the Stripe-Signature header only."""
    provider = _provider()
    payload = await request.body()
    try:
        event = provider.parse_webhook(payload, request.headers.get("Stripe-Signature"))
    except WebhookSignatureError as exc:
        raise InvalidSignature() from exc
    processed = await handle_webhook(session, settings, event)
    return {"received": True, "processed": processed}
