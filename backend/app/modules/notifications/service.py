"""Notification bell: derived from current data, no separate notification records.

- ``handover``: a customer waits for a human (open, unassigned ticket) - all staff;
- ``assigned``: a ticket assigned to the current user that is not resolved yet;
- ``document_failed``: a document could not be processed - company admins only.

Only the last ``WINDOW`` is considered. Items newer than ``users.notifications_seen_at`` count
as unread; "mark all as read" moves that time forward.
"""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select

from app.db import TenantSession
from app.modules.auth.deps import CurrentUser
from app.modules.auth.models import UserRole
from app.modules.chat.models import Conversation, ConversationStatus
from app.modules.handover.models import Ticket, TicketStatus
from app.modules.knowledge.models import Document, IndexStatus

WINDOW = timedelta(days=14)
LIMIT = 30


@dataclass(frozen=True, slots=True)
class Notification:
    id: str
    kind: str  # handover | assigned | document_failed
    title: str
    number: int | None
    at: datetime
    conversation_id: uuid.UUID | None
    unread: bool


class NotificationService:
    def __init__(self, session: TenantSession) -> None:
        self.session = session

    async def list(self, current: CurrentUser, now: datetime | None = None) -> list[Notification]:
        now = now or datetime.now(UTC)
        since = now - WINDOW
        cid = current.company.id
        seen = current.user.notifications_seen_at
        items: list[tuple[str, str, str, int | None, datetime, uuid.UUID | None]] = []

        waiting = await self.session.execute(
            select(Ticket)
            .join(Conversation, Conversation.id == Ticket.conversation_id)
            .where(
                Ticket.company_id == cid,
                Conversation.company_id == cid,
                Conversation.status == ConversationStatus.WAITING_FOR_HUMAN,
                Ticket.status == TicketStatus.OPEN,
                Ticket.updated_at >= since,
            )
        )
        for t in waiting.scalars():
            items.append(
                (
                    f"handover:{t.id}",
                    "handover",
                    t.subject,
                    t.number,
                    t.updated_at,
                    t.conversation_id,
                )
            )

        assigned = await self.session.execute(
            select(Ticket).where(
                Ticket.company_id == cid,
                Ticket.assignee_id == current.user.id,
                Ticket.status != TicketStatus.RESOLVED,
                Ticket.updated_at >= since,
            )
        )
        for t in assigned.scalars():
            items.append(
                (
                    f"assigned:{t.id}",
                    "assigned",
                    t.subject,
                    t.number,
                    t.updated_at,
                    t.conversation_id,
                )
            )

        if current.user.role == UserRole.COMPANY_ADMIN:
            failed = await self.session.execute(
                select(Document).where(
                    Document.company_id == cid,
                    Document.status == IndexStatus.FAILED,
                    Document.updated_at >= since,
                )
            )
            for d in failed.scalars():
                items.append(
                    (f"document:{d.id}", "document_failed", d.title, None, d.updated_at, None)
                )

        items.sort(key=lambda item: item[4], reverse=True)
        return [
            Notification(
                id=key,
                kind=kind,
                title=title,
                number=number,
                at=at,
                conversation_id=conversation_id,
                unread=seen is None or at > seen,
            )
            for key, kind, title, number, at, conversation_id in items[:LIMIT]
        ]

    async def mark_seen(self, current: CurrentUser) -> None:
        # Database time: the notification times come from the database clock as well.
        current.user.notifications_seen_at = func.now()
        await self.session.commit()
        await self.session.refresh(current.user, ["notifications_seen_at"])
