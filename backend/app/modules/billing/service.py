"""Billing logic: access and limits per company, checkout/portal, Stripe webhook processing.

ADR 0015. Rules:
- BILLING_PROVIDER=none: every company is unlimited (no checks at all).
- Trial (14 days, Business limits) -> paid plan via Stripe Checkout.
- Payment overdue: full service for BILLING_GRACE_DAYS, then inactive.
- Inactive (trial expired, overdue beyond grace, canceled): the website chat is switched off and
  uploads/invitations are blocked; the app stays usable (e.g. data export, choosing a plan).
- Monthly conversation limit reached: the assistant no longer answers new conversations of the
  month; they are handed over to the team (no conversation is lost).
"""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import BillingProviderName, Settings
from app.core.errors import AppError, Conflict, Forbidden, NotFound
from app.core.logging import get_logger
from app.modules.audit import service as audit
from app.modules.auth.models import User
from app.modules.billing.models import BillingEvent, Subscription, SubscriptionStatus
from app.modules.billing.plans import PAID_PLANS, PLANS, Plan, PlanId, price_ids
from app.modules.billing.provider import BillingProvider, CheckoutRequest, WebhookEvent
from app.modules.chat.models import Conversation
from app.modules.knowledge.models import Document

log = get_logger(__name__)

# Calendar month in German local time (same convention as the dashboard).
_MONTH_START = (
    "(date_trunc('month', now() AT TIME ZONE 'Europe/Berlin') AT TIME ZONE 'Europe/Berlin')"
)


class SubscriptionInactive(Forbidden):
    code = "subscription_inactive"
    message = "The subscription is not active"


class PlanLimitReached(Forbidden):
    code = "plan_limit"
    message = "The plan limit has been reached"


class BillingDisabled(AppError):
    status_code = 404
    code = "billing_disabled"
    message = "Billing is not enabled"


@dataclass(frozen=True, slots=True)
class Access:
    active: bool
    plan: Plan
    status: SubscriptionStatus | None
    reason: str | None = None  # trial_expired | payment_overdue | canceled | no_subscription


@dataclass(frozen=True, slots=True)
class Usage:
    conversations_this_month: int
    documents: int
    users: int


def billing_enabled(settings: Settings) -> bool:
    return settings.billing_provider != BillingProviderName.NONE


def evaluate(sub: Subscription | None, settings: Settings, now: datetime | None = None) -> Access:
    """Pure decision whether a company may use the service, and with which limits."""
    if not billing_enabled(settings):
        return Access(True, PLANS[PlanId.UNLIMITED], SubscriptionStatus.ACTIVE)
    if sub is None:
        return Access(False, PLANS[PlanId.TRIAL], None, "no_subscription")
    now = now or datetime.now(UTC)
    plan = PLANS[sub.plan]
    if sub.status == SubscriptionStatus.TRIALING:
        if sub.trial_ends_at is not None and now < sub.trial_ends_at:
            return Access(True, plan, sub.status)
        return Access(False, plan, sub.status, "trial_expired")
    if sub.status == SubscriptionStatus.ACTIVE:
        return Access(True, plan, sub.status)
    if sub.status == SubscriptionStatus.PAST_DUE:
        since = sub.past_due_since or now
        if now < since + timedelta(days=settings.billing_grace_days):
            return Access(True, plan, sub.status)
        return Access(False, plan, sub.status, "payment_overdue")
    return Access(False, plan, sub.status, "canceled")


def new_trial(company_id: uuid.UUID, settings: Settings) -> Subscription:
    return Subscription(
        company_id=company_id,
        plan=PlanId.TRIAL,
        status=SubscriptionStatus.TRIALING,
        trial_ends_at=datetime.now(UTC) + timedelta(days=settings.billing_trial_days),
        cancel_at_period_end=False,
    )


def price_for(plan: PlanId, settings: Settings) -> str | None:
    if settings.billing_provider == BillingProviderName.FAKE:
        return price_ids(settings).get(plan) or f"price_fake_{plan.value}"
    return price_ids(settings).get(plan)


def plan_for(price_id: str | None, settings: Settings) -> PlanId | None:
    for plan in PAID_PLANS:
        if price_id and price_for(plan, settings) == price_id:
            return plan
    return None


class BillingService:
    """Per-company checks; runs in the tenant session (RLS) with explicit company filters."""

    def __init__(self, session: AsyncSession, settings: Settings) -> None:
        self.session = session
        self.settings = settings

    async def subscription(self, company_id: uuid.UUID) -> Subscription | None:
        return (
            await self.session.execute(
                select(Subscription).where(Subscription.company_id == company_id)
            )
        ).scalar_one_or_none()

    async def access(self, company_id: uuid.UUID) -> Access:
        if not billing_enabled(self.settings):
            return evaluate(None, self.settings)
        return evaluate(await self.subscription(company_id), self.settings)

    async def usage(self, company_id: uuid.UUID) -> Usage:
        conversations = await self.session.scalar(
            select(func.count())
            .select_from(Conversation)
            .where(
                Conversation.company_id == company_id,
                Conversation.started_at >= text(_MONTH_START),
            )
        )
        documents = await self.session.scalar(
            select(func.count()).select_from(Document).where(Document.company_id == company_id)
        )
        users = await self.session.scalar(
            select(func.count())
            .select_from(User)
            .where(User.company_id == company_id, User.is_active.is_(True))
        )
        return Usage(int(conversations or 0), int(documents or 0), int(users or 0))

    async def require_active(self, company_id: uuid.UUID) -> Access:
        access = await self.access(company_id)
        if not access.active:
            raise SubscriptionInactive()
        return access

    async def check_document_limit(self, company_id: uuid.UUID) -> None:
        access = await self.require_active(company_id)
        limit = access.plan.documents
        if limit is not None and (await self.usage(company_id)).documents >= limit:
            raise PlanLimitReached(code="plan_limit_documents")

    async def check_user_limit(self, company_id: uuid.UUID) -> None:
        access = await self.require_active(company_id)
        limit = access.plan.users
        if limit is not None and (await self.usage(company_id)).users >= limit:
            raise PlanLimitReached(code="plan_limit_users")

    async def conversation_over_limit(self, conversation: Conversation) -> bool:
        """True if this conversation is beyond the plan's monthly number of AI conversations."""
        access = await self.access(conversation.company_id)
        limit = access.plan.conversations_per_month
        if limit is None:
            return False
        position = await self.session.scalar(
            select(func.count())
            .select_from(Conversation)
            .where(
                Conversation.company_id == conversation.company_id,
                Conversation.started_at >= text(_MONTH_START),
                Conversation.started_at <= conversation.started_at,
            )
        )
        return int(position or 0) > limit

    # --- checkout and portal (company admins) ------------------------------------------

    async def checkout(
        self, provider: BillingProvider, company_id: uuid.UUID, name: str, email: str, plan: PlanId
    ) -> str:
        price = price_for(plan, self.settings)
        if price is None:
            raise NotFound(code="plan_unavailable")
        sub = await self.subscription(company_id)
        if sub is None:
            sub = new_trial(company_id, self.settings)
            self.session.add(sub)
        if sub.stripe_subscription_id and sub.status in (
            SubscriptionStatus.ACTIVE,
            SubscriptionStatus.PAST_DUE,
        ):
            # Plan changes and cancellations happen in the customer portal.
            raise Conflict("Already subscribed", code="already_subscribed")
        if sub.stripe_customer_id is None:
            sub.stripe_customer_id = await provider.create_customer(company_id, name, email)
        await self.session.commit()
        base = self.settings.frontend_url.rstrip("/")
        return await provider.create_checkout(
            CheckoutRequest(
                company_id=company_id,
                customer_id=sub.stripe_customer_id,
                price_id=price,
                success_url=f"{base}/billing?checkout=success",
                cancel_url=f"{base}/billing?checkout=cancel",
            )
        )

    async def portal(self, provider: BillingProvider, company_id: uuid.UUID) -> str:
        sub = await self.subscription(company_id)
        if sub is None or sub.stripe_customer_id is None:
            raise Conflict("No billing account yet", code="no_billing_account")
        return await provider.create_portal(
            sub.stripe_customer_id, f"{self.settings.frontend_url.rstrip('/')}/billing"
        )


# --- Stripe webhooks (platform session: the event is not bound to a signed-in tenant) -----

_STRIPE_STATUS = {
    "active": SubscriptionStatus.ACTIVE,
    "trialing": SubscriptionStatus.ACTIVE,
    "past_due": SubscriptionStatus.PAST_DUE,
    "unpaid": SubscriptionStatus.CANCELED,
    "canceled": SubscriptionStatus.CANCELED,
    "incomplete_expired": SubscriptionStatus.CANCELED,
    "paused": SubscriptionStatus.CANCELED,
}


def _uuid(value: Any) -> uuid.UUID | None:
    try:
        return uuid.UUID(str(value))
    except (TypeError, ValueError):
        return None


async def _find(
    session: AsyncSession, company_id: uuid.UUID | None, customer_id: str | None
) -> Subscription | None:
    if company_id is not None:
        found = (
            await session.execute(select(Subscription).where(Subscription.company_id == company_id))
        ).scalar_one_or_none()
        if found is not None:
            return found
    if customer_id:
        return (
            await session.execute(
                select(Subscription).where(Subscription.stripe_customer_id == customer_id)
            )
        ).scalar_one_or_none()
    return None


def _timestamp(value: Any) -> datetime | None:
    return datetime.fromtimestamp(int(value), UTC) if value else None


async def handle_webhook(session: AsyncSession, settings: Settings, event: WebhookEvent) -> bool:
    """Applies a verified event once. Returns False for duplicates."""
    session.add(BillingEvent(id=event.id, type=event.type[:100]))
    try:
        await session.flush()
    except IntegrityError:
        await session.rollback()
        return False

    obj = event.data
    if event.type == "checkout.session.completed":
        sub = await _find(session, _uuid(obj.get("client_reference_id")), obj.get("customer"))
        if sub is not None:
            sub.stripe_customer_id = sub.stripe_customer_id or obj.get("customer")
            sub.stripe_subscription_id = obj.get("subscription") or sub.stripe_subscription_id
    elif event.type in (
        "customer.subscription.created",
        "customer.subscription.updated",
        "customer.subscription.deleted",
    ):
        await _apply_subscription(session, settings, event)
    await session.commit()
    return True


async def _apply_subscription(
    session: AsyncSession, settings: Settings, event: WebhookEvent
) -> None:
    obj = event.data
    metadata = obj.get("metadata") or {}
    sub = await _find(session, _uuid(metadata.get("company_id")), obj.get("customer"))
    if sub is None:
        log.warning("billing_subscription_unknown", event_id=event.id)
        return
    created = datetime.fromtimestamp(event.created, UTC)
    if sub.stripe_event_at is not None and created < sub.stripe_event_at:
        return  # an older event arriving late

    if event.type == "customer.subscription.deleted":
        status: SubscriptionStatus | None = SubscriptionStatus.CANCELED
    else:
        status = _STRIPE_STATUS.get(str(obj.get("status")))
    if status is None:
        return  # "incomplete": first payment still pending, keep the current state

    items = (obj.get("items") or {}).get("data") or [{}]
    price_id = (items[0].get("price") or {}).get("id")
    plan = plan_for(price_id, settings)
    if plan is None and status != SubscriptionStatus.CANCELED:
        log.error("billing_unknown_price", event_id=event.id)
        return

    before = (sub.plan, sub.status)
    if plan is not None:
        sub.plan = plan
    sub.status = status
    sub.past_due_since = (
        (sub.past_due_since or created) if status == SubscriptionStatus.PAST_DUE else None
    )
    sub.cancel_at_period_end = bool(obj.get("cancel_at_period_end"))
    sub.current_period_end = _timestamp(
        obj.get("current_period_end") or items[0].get("current_period_end")
    )
    sub.stripe_subscription_id = obj.get("id") or sub.stripe_subscription_id
    sub.stripe_customer_id = sub.stripe_customer_id or obj.get("customer")
    sub.stripe_event_at = created
    if (sub.plan, sub.status) != before:
        audit.record(
            session,
            company_id=sub.company_id,
            actor_user_id=None,
            action="billing.subscription_changed",
            entity_type="subscription",
            entity_id=sub.id,
            meta={"plan": sub.plan.value, "status": sub.status.value},
        )
        log.info(
            "billing_subscription_changed",
            company_id=str(sub.company_id),
            plan=sub.plan.value,
            status=sub.status.value,
        )
