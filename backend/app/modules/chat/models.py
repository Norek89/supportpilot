"""Channels, conversations and messages.

A channel is how customers reach a company (MVP: the website widget). New channels (e-mail,
WhatsApp) only add a ``ChannelType`` and an adapter; conversations and messages stay the same.
"""

import uuid
from datetime import datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import ForeignKey, Index, String, Text, func
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.types import str_enum
from app.db import Base, TenantMixin, TimestampMixin, UUIDPrimaryKeyMixin


class ChannelType(StrEnum):
    WEB_WIDGET = "web_widget"


class Channel(UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin, Base):
    __tablename__ = "channels"

    channel_type: Mapped[ChannelType] = mapped_column(str_enum(ChannelType, "channel_type"))
    # Public identifier embedded in customer websites. Not a secret; access is limited by
    # allowed_origins and rate limits.
    public_key: Mapped[str] = mapped_column(String(64), unique=True)
    is_enabled: Mapped[bool] = mapped_column(default=False)
    allowed_origins: Mapped[list[str]] = mapped_column(
        ARRAY(String(255)), default=list, server_default="{}"
    )
    # Presentation only: title, greeting, color, position, privacy_url.
    settings: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, server_default="{}")


class ConversationStatus(StrEnum):
    BOT = "bot"
    WAITING_FOR_HUMAN = "waiting_for_human"
    HUMAN = "human"
    CLOSED = "closed"


class Conversation(UUIDPrimaryKeyMixin, TenantMixin, Base):
    __tablename__ = "conversations"
    __table_args__ = (
        Index(None, "company_id", "status", "last_message_at"),
        Index(None, "last_message_at"),  # retention job
    )

    channel_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("channels.id", ondelete="CASCADE"), index=True
    )
    status: Mapped[ConversationStatus] = mapped_column(
        str_enum(ConversationStatus, "conversation_status"), default=ConversationStatus.BOT
    )
    # The visitor proves ownership with a random token; only its hash is stored.
    visitor_token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    locale: Mapped[str] = mapped_column(String(8), default="de")
    handover_reason: Mapped[str | None] = mapped_column(String(32))
    # Operator currently responsible (set on takeover).
    assigned_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    started_at: Mapped[datetime] = mapped_column(server_default=func.now())
    last_message_at: Mapped[datetime] = mapped_column(server_default=func.now())
    closed_at: Mapped[datetime | None]


class MessageSender(StrEnum):
    VISITOR = "visitor"
    BOT = "bot"
    OPERATOR = "operator"
    SYSTEM = "system"


class Message(UUIDPrimaryKeyMixin, TenantMixin, Base):
    __tablename__ = "messages"
    __table_args__ = (Index(None, "conversation_id", "created_at"),)

    conversation_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("conversations.id", ondelete="CASCADE")
    )
    sender: Mapped[MessageSender] = mapped_column(str_enum(MessageSender, "message_sender"))
    sender_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    content: Mapped[str] = mapped_column(Text)
    # Bot bookkeeping (traceability and later dashboards).
    handover_reason: Mapped[str | None] = mapped_column(String(32))
    top_score: Mapped[float | None]
    llm_model: Mapped[str | None] = mapped_column(String(64))
    input_tokens: Mapped[int] = mapped_column(default=0)
    output_tokens: Mapped[int] = mapped_column(default=0)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class MessageSource(UUIDPrimaryKeyMixin, TenantMixin, Base):
    """Which knowledge passages an answer was generated from (spec: always store)."""

    __tablename__ = "message_sources"

    message_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("messages.id", ondelete="CASCADE"), index=True
    )
    # References survive as a snapshot (title/snippet) even if the knowledge is deleted later.
    chunk_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("chunks.id", ondelete="SET NULL"))
    document_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("documents.id", ondelete="SET NULL")
    )
    faq_item_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("faq_items.id", ondelete="SET NULL")
    )
    rank: Mapped[int]
    score: Mapped[float]
    title: Mapped[str] = mapped_column(String(300))
    page: Mapped[int | None]
    snippet: Mapped[str] = mapped_column(Text)
