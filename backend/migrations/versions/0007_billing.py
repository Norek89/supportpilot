"""Billing: one subscription per company, processed Stripe webhook events.

Revision ID: 0007
Revises: 0006
Create Date: 2026-10-03 12:29:58.287081
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op


revision: str = '0007'
down_revision: str | None = '0006'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Platform-level (no tenant data, no payload): only the platform role may use it.
    op.create_table('billing_events',
    sa.Column('id', sa.String(length=255), nullable=False),
    sa.Column('type', sa.String(length=100), nullable=False),
    sa.Column('received_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_billing_events'))
    )
    op.execute("GRANT SELECT, INSERT, DELETE ON billing_events TO app_platform")

    op.create_table('subscriptions',
    sa.Column('plan', sa.Enum('trial', 'starter', 'business', 'pro', 'unlimited', name='plan_id', native_enum=False, create_constraint=False, length=32), nullable=False),
    sa.Column('status', sa.Enum('trialing', 'active', 'past_due', 'canceled', name='subscription_status', native_enum=False, create_constraint=False, length=32), nullable=False),
    sa.Column('trial_ends_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('current_period_end', sa.DateTime(timezone=True), nullable=True),
    sa.Column('cancel_at_period_end', sa.Boolean(), nullable=False),
    sa.Column('past_due_since', sa.DateTime(timezone=True), nullable=True),
    sa.Column('stripe_customer_id', sa.String(length=255), nullable=True),
    sa.Column('stripe_subscription_id', sa.String(length=255), nullable=True),
    sa.Column('stripe_event_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('company_id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("plan IN ('trial', 'starter', 'business', 'pro', 'unlimited')", name=op.f('ck_subscriptions_plan_id')),
    sa.CheckConstraint("status IN ('trialing', 'active', 'past_due', 'canceled')", name=op.f('ck_subscriptions_subscription_status')),
    sa.ForeignKeyConstraint(['company_id'], ['companies.id'], name=op.f('fk_subscriptions_company_id_companies'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_subscriptions')),
    sa.UniqueConstraint('company_id', name=op.f('uq_subscriptions_company_id')),
    sa.UniqueConstraint('stripe_customer_id', name=op.f('uq_subscriptions_stripe_customer_id')),
    sa.UniqueConstraint('stripe_subscription_id', name=op.f('uq_subscriptions_stripe_subscription_id'))
    )
    op.create_index(op.f('ix_subscriptions_company_id'), 'subscriptions', ['company_id'], unique=False)

    op.execute("ALTER TABLE subscriptions ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE subscriptions FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY tenant_isolation ON subscriptions "
        "USING (company_id = app_current_company_id()) "
        "WITH CHECK (company_id = app_current_company_id())"
    )
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON subscriptions TO app_user, app_platform")

    # Existing companies start a fresh trial.
    op.execute(
        "INSERT INTO subscriptions (id, company_id, plan, status, trial_ends_at, cancel_at_period_end) "
        "SELECT gen_random_uuid(), id, 'trial', 'trialing', now() + interval '14 days', false "
        "FROM companies"
    )


def downgrade() -> None:
    op.drop_index(op.f('ix_subscriptions_company_id'), table_name='subscriptions')
    op.drop_table('subscriptions')
    op.drop_table('billing_events')
