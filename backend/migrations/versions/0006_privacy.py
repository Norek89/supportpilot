"""Privacy: scheduled company deletion (30-day grace period) and retention bounds.

Revision ID: 0006
Revises: 0005
Create Date: 2026-10-03 12:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op


revision: str = '0006'
down_revision: str | None = '0005'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        'companies', sa.Column('deletion_scheduled_for', sa.DateTime(timezone=True), nullable=True)
    )
    op.create_check_constraint(
        op.f('ck_companies_retention_days_range'),
        'companies',
        'retention_days BETWEEN 30 AND 3650',
    )
    # The retention job looks up inactive conversations by age.
    op.create_index(
        op.f('ix_conversations_last_message_at'), 'conversations', ['last_message_at'], unique=False
    )


def downgrade() -> None:
    op.drop_index(op.f('ix_conversations_last_message_at'), table_name='conversations')
    op.drop_constraint(op.f('ck_companies_retention_days_range'), 'companies', type_='check')
    op.drop_column('companies', 'deletion_scheduled_for')
