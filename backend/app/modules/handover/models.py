"""Tickets for conversations handed over to humans, internal notes and knowledge gaps."""

import uuid
from datetime import datetime
from enum import StrEnum

from sqlalchemy import ForeignKey, Index, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.types import str_enum
from app.db import Base, TenantMixin, TimestampMixin, UUIDPrimaryKeyMixin


class TicketStatus(StrEnum):
    OPEN = "open"  # waiting for someone to take care of it
    PENDING = "pending"  # being handled
    RESOLVED = "resolved"


class Ticket(UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin, Base):
    """One ticket per conversation; it is reopened if the conversation is handed over again."""

    __tablename__ = "tickets"
    __table_args__ = (
        UniqueConstraint("company_id", "number"),
        Index(None, "company_id", "status", "created_at"),
    )

    conversation_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("conversations.id", ondelete="CASCADE"), unique=True
    )
    number: Mapped[int]  # per company, human-friendly (#1, #2, …)
    status: Mapped[TicketStatus] = mapped_column(
        str_enum(TicketStatus, "ticket_status"), default=TicketStatus.OPEN
    )
    subject: Mapped[str] = mapped_column(String(200))
    reason: Mapped[str] = mapped_column(String(32))
    assignee_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    resolved_at: Mapped[datetime | None]


class TicketNote(UUIDPrimaryKeyMixin, TenantMixin, Base):
    """Internal note, never shown to the customer."""

    __tablename__ = "ticket_notes"

    ticket_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("tickets.id", ondelete="CASCADE"), index=True
    )
    author_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    content: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class GapStatus(StrEnum):
    OPEN = "open"
    RESOLVED = "resolved"


class KnowledgeGap(UUIDPrimaryKeyMixin, TenantMixin, Base):
    """A customer question the assistant could not answer (input for the dashboard)."""

    __tablename__ = "knowledge_gaps"
    __table_args__ = (Index(None, "company_id", "status", "created_at"),)

    conversation_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("conversations.id", ondelete="CASCADE")
    )
    message_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("messages.id", ondelete="SET NULL")
    )
    question: Mapped[str] = mapped_column(Text)
    reason: Mapped[str] = mapped_column(String(32))
    top_score: Mapped[float | None]
    status: Mapped[GapStatus] = mapped_column(
        str_enum(GapStatus, "gap_status"), default=GapStatus.OPEN
    )
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
