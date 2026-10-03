"""Handover: tickets, internal notes, knowledge gaps, conversation assignee, ticket numbers.

Revision ID: 0005
Revises: 0004
Create Date: 2026-09-30 21:22:08.790158
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op


revision: str = '0005'
down_revision: str | None = '0004'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

NEW_TENANT_TABLES = ("tickets", "ticket_notes", "knowledge_gaps")


def upgrade() -> None:
    op.create_table('tickets',
    sa.Column('conversation_id', sa.Uuid(), nullable=False),
    sa.Column('number', sa.Integer(), nullable=False),
    sa.Column('status', sa.Enum('open', 'pending', 'resolved', name='ticket_status', native_enum=False, create_constraint=False, length=32), nullable=False),
    sa.Column('subject', sa.String(length=200), nullable=False),
    sa.Column('reason', sa.String(length=32), nullable=False),
    sa.Column('assignee_id', sa.Uuid(), nullable=True),
    sa.Column('resolved_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('company_id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("status IN ('open', 'pending', 'resolved')", name=op.f('ck_tickets_ticket_status')),
    sa.ForeignKeyConstraint(['assignee_id'], ['users.id'], name=op.f('fk_tickets_assignee_id_users'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['company_id'], ['companies.id'], name=op.f('fk_tickets_company_id_companies'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['conversation_id'], ['conversations.id'], name=op.f('fk_tickets_conversation_id_conversations'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_tickets')),
    sa.UniqueConstraint('company_id', 'number', name=op.f('uq_tickets_company_id_number')),
    sa.UniqueConstraint('conversation_id', name=op.f('uq_tickets_conversation_id'))
    )
    op.create_index(op.f('ix_tickets_company_id'), 'tickets', ['company_id'], unique=False)
    op.create_index(op.f('ix_tickets_company_id_status_created_at'), 'tickets', ['company_id', 'status', 'created_at'], unique=False)
    op.create_table('knowledge_gaps',
    sa.Column('conversation_id', sa.Uuid(), nullable=False),
    sa.Column('message_id', sa.Uuid(), nullable=True),
    sa.Column('question', sa.Text(), nullable=False),
    sa.Column('reason', sa.String(length=32), nullable=False),
    sa.Column('top_score', sa.Double(), nullable=True),
    sa.Column('status', sa.Enum('open', 'resolved', name='gap_status', native_enum=False, create_constraint=False, length=32), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('company_id', sa.Uuid(), nullable=False),
    sa.CheckConstraint("status IN ('open', 'resolved')", name=op.f('ck_knowledge_gaps_gap_status')),
    sa.ForeignKeyConstraint(['company_id'], ['companies.id'], name=op.f('fk_knowledge_gaps_company_id_companies'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['conversation_id'], ['conversations.id'], name=op.f('fk_knowledge_gaps_conversation_id_conversations'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['message_id'], ['messages.id'], name=op.f('fk_knowledge_gaps_message_id_messages'), ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_knowledge_gaps'))
    )
    op.create_index(op.f('ix_knowledge_gaps_company_id'), 'knowledge_gaps', ['company_id'], unique=False)
    op.create_index(op.f('ix_knowledge_gaps_company_id_status_created_at'), 'knowledge_gaps', ['company_id', 'status', 'created_at'], unique=False)
    op.create_table('ticket_notes',
    sa.Column('ticket_id', sa.Uuid(), nullable=False),
    sa.Column('author_id', sa.Uuid(), nullable=True),
    sa.Column('content', sa.Text(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('company_id', sa.Uuid(), nullable=False),
    sa.ForeignKeyConstraint(['author_id'], ['users.id'], name=op.f('fk_ticket_notes_author_id_users'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['company_id'], ['companies.id'], name=op.f('fk_ticket_notes_company_id_companies'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['ticket_id'], ['tickets.id'], name=op.f('fk_ticket_notes_ticket_id_tickets'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_ticket_notes'))
    )
    op.create_index(op.f('ix_ticket_notes_company_id'), 'ticket_notes', ['company_id'], unique=False)
    op.create_index(op.f('ix_ticket_notes_ticket_id'), 'ticket_notes', ['ticket_id'], unique=False)
    op.add_column('companies', sa.Column('ticket_counter', sa.Integer(), server_default='0', nullable=False))
    op.add_column('conversations', sa.Column('assigned_user_id', sa.Uuid(), nullable=True))
    op.create_foreign_key(op.f('fk_conversations_assigned_user_id_users'), 'conversations', 'users', ['assigned_user_id'], ['id'], ondelete='SET NULL')

    for table in NEW_TENANT_TABLES:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY tenant_isolation ON {table} "
            "USING (company_id = app_current_company_id()) "
            "WITH CHECK (company_id = app_current_company_id())"
        )
        op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {table} TO app_user, app_platform")



def downgrade() -> None:
    op.drop_constraint(op.f('fk_conversations_assigned_user_id_users'), 'conversations', type_='foreignkey')
    op.drop_column('conversations', 'assigned_user_id')
    op.drop_column('companies', 'ticket_counter')
    op.drop_index(op.f('ix_ticket_notes_ticket_id'), table_name='ticket_notes')
    op.drop_index(op.f('ix_ticket_notes_company_id'), table_name='ticket_notes')
    op.drop_table('ticket_notes')
    op.drop_index(op.f('ix_knowledge_gaps_company_id_status_created_at'), table_name='knowledge_gaps')
    op.drop_index(op.f('ix_knowledge_gaps_company_id'), table_name='knowledge_gaps')
    op.drop_table('knowledge_gaps')
    op.drop_index(op.f('ix_tickets_company_id_status_created_at'), table_name='tickets')
    op.drop_index(op.f('ix_tickets_company_id'), table_name='tickets')
    op.drop_table('tickets')
