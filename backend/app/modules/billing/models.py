"""Subscriptions (one per company) and processed Stripe webhook events."""

from datetime import datetime
from enum import StrEnum

from sqlalchemy import String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.types import str_enum
from app.db import Base, TenantMixin, TimestampMixin, UUIDPrimaryKeyMixin
from app.modules.billing.plans import PlanId


class SubscriptionStatus(StrEnum):
    TRIALING = "trialing"  # our own trial, no payment method needed
    ACTIVE = "active"
    PAST_DUE = "past_due"  # payment failed; service continues during the grace period
    CANCELED = "canceled"  # ended (also: unpaid after Stripe's retries, expired checkout)


class Subscription(UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin, Base):
    __tablename__ = "subscriptions"
    __table_args__ = (UniqueConstraint("company_id"),)

    plan: Mapped[PlanId] = mapped_column(str_enum(PlanId, "plan_id"), default=PlanId.TRIAL)
    status: Mapped[SubscriptionStatus] = mapped_column(
        str_enum(SubscriptionStatus, "subscription_status"), default=SubscriptionStatus.TRIALING
    )
    trial_ends_at: Mapped[datetime | None]
    current_period_end: Mapped[datetime | None]
    cancel_at_period_end: Mapped[bool] = mapped_column(default=False)
    past_due_since: Mapped[datetime | None]
    stripe_customer_id: Mapped[str | None] = mapped_column(String(255), unique=True)
    stripe_subscription_id: Mapped[str | None] = mapped_column(String(255), unique=True)
    # Creation time of the last applied Stripe event: older, late deliveries are ignored.
    stripe_event_at: Mapped[datetime | None]


class BillingEvent(Base):
    """Processed webhook events (idempotency). Platform-level, holds no event payload."""

    __tablename__ = "billing_events"

    id: Mapped[str] = mapped_column(String(255), primary_key=True)  # Stripe event id
    type: Mapped[str] = mapped_column(String(100))
    received_at: Mapped[datetime] = mapped_column(server_default=func.now())
