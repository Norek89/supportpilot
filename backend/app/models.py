"""Import every model so ``Base.metadata`` is complete (Alembic, tests)."""

from app.db import Base
from app.modules.audit.models import AuditLog, PlatformAuditLog
from app.modules.auth.models import (
    PlatformAdmin,
    PlatformRefreshToken,
    RefreshToken,
    User,
    UserToken,
)
from app.modules.billing.models import BillingEvent, Subscription
from app.modules.chat.models import Channel, Conversation, Message, MessageSource
from app.modules.handover.models import KnowledgeGap, Ticket, TicketNote
from app.modules.knowledge.models import Chunk, Document, FaqItem
from app.modules.tenancy.models import Company

__all__ = [
    "AuditLog",
    "Base",
    "BillingEvent",
    "Channel",
    "Chunk",
    "Company",
    "Conversation",
    "Document",
    "FaqItem",
    "KnowledgeGap",
    "Message",
    "MessageSource",
    "PlatformAdmin",
    "PlatformAuditLog",
    "PlatformRefreshToken",
    "RefreshToken",
    "Subscription",
    "Ticket",
    "TicketNote",
    "User",
    "UserToken",
]
