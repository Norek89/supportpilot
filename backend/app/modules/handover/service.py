"""Operator inbox: take over conversations, reply live, hand back to the bot, close; tickets."""

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import distinct_on

from app.config import Settings
from app.core.errors import AppError, Conflict, NotFound
from app.db import TenantSession
from app.modules.audit import service as audit
from app.modules.auth.deps import CurrentUser
from app.modules.auth.models import User
from app.modules.chat.models import (
    Channel,
    Conversation,
    ConversationStatus,
    Message,
    MessageSender,
    MessageSource,
)
from app.modules.chat.service import ConversationService, message_payload
from app.modules.handover.models import Ticket, TicketNote, TicketStatus
from app.modules.handover.schemas import (
    ConversationListItem,
    NoteOut,
    TicketBrief,
    TicketOut,
    TicketUpdate,
)
from app.modules.handover.tickets import ensure_ticket
from app.providers.registry import Providers
from app.realtime.bus import EventBus, inbox_topic

TAKEOVER_TEXT = {
    "de": "Eine Mitarbeiterin oder ein Mitarbeiter ist jetzt für Sie da.",
    "en": "A member of our team is now here to help you.",
}
RELEASE_TEXT = {
    "de": "Sie sprechen jetzt wieder mit unserem digitalen Assistenten.",
    "en": "You are now talking to our digital assistant again.",
}
CLOSE_TEXT = {
    "de": "Das Gespräch wurde beendet. Vielen Dank für Ihre Nachricht!",
    "en": "The conversation has been closed. Thank you for your message!",
}

STATUS_FILTERS: dict[str, tuple[ConversationStatus, ...]] = {
    "waiting": (ConversationStatus.WAITING_FOR_HUMAN,),
    "active": (ConversationStatus.HUMAN,),
    "bot": (ConversationStatus.BOT,),
    "closed": (ConversationStatus.CLOSED,),
    "all": tuple(ConversationStatus),
}


class InvalidAssignee(AppError):
    code = "invalid_assignee"
    message = "The user cannot be assigned"


def _now() -> datetime:
    return datetime.now(UTC)


class InboxService:
    def __init__(
        self,
        session: TenantSession,
        providers: Providers,
        settings: Settings,
        bus: EventBus,
    ) -> None:
        self.session = session
        self.bus = bus
        self.conversations = ConversationService(session, providers, settings, bus)

    # --- helpers -------------------------------------------------------------------------

    async def _names(self, current: CurrentUser, ids: set[uuid.UUID]) -> dict[uuid.UUID, str]:
        if not ids:
            return {}
        rows = await self.session.execute(
            select(User.id, User.full_name, User.email).where(
                User.id.in_(ids), User.company_id == current.company.id
            )
        )
        return {uid: (name or email) for uid, name, email in rows}

    async def _conversation(self, current: CurrentUser, conversation_id: uuid.UUID) -> Conversation:
        conversation = (
            await self.session.execute(
                select(Conversation)
                .where(
                    Conversation.id == conversation_id,
                    Conversation.company_id == current.company.id,
                )
                .with_for_update()
            )
        ).scalar_one_or_none()
        if conversation is None:
            raise NotFound()
        return conversation

    async def _channel(self, conversation: Conversation) -> Channel:
        channel = await self.session.get(Channel, conversation.channel_id)
        assert channel is not None  # noqa: S101 - FK
        return channel

    async def _ticket(self, current: CurrentUser, conversation_id: uuid.UUID) -> Ticket | None:
        return (
            await self.session.execute(
                select(Ticket).where(
                    Ticket.conversation_id == conversation_id,
                    Ticket.company_id == current.company.id,
                )
            )
        ).scalar_one_or_none()

    def _system(self, conversation: Conversation, texts: dict[str, str]) -> Message:
        return self.conversations._add_message(
            conversation, MessageSender.SYSTEM, texts.get(conversation.locale, texts["de"])
        )

    async def _finish(
        self, conversation: Conversation, messages: list[Message], status_changed: bool
    ) -> list[dict[str, Any]]:
        await self.session.commit()
        payloads = [message_payload(m) for m in messages]
        await self.conversations.publish(
            conversation, await self._channel(conversation), payloads, status_changed
        )
        return payloads

    # --- listing -------------------------------------------------------------------------

    async def agents(self, current: CurrentUser) -> list[tuple[uuid.UUID, str]]:
        rows = await self.session.execute(
            select(User.id, User.full_name, User.email)
            .where(
                User.company_id == current.company.id,
                User.is_active.is_(True),
                User.password_hash.is_not(None),
            )
            .order_by(User.full_name, User.email)
        )
        return [(uid, name or email) for uid, name, email in rows]

    async def summary(self, current: CurrentUser) -> tuple[int, int]:
        base = select(func.count()).select_from(Conversation)
        waiting = await self.session.scalar(
            base.where(
                Conversation.company_id == current.company.id,
                Conversation.status == ConversationStatus.WAITING_FOR_HUMAN,
            )
        )
        mine = await self.session.scalar(
            base.where(
                Conversation.company_id == current.company.id,
                Conversation.status == ConversationStatus.HUMAN,
                Conversation.assigned_user_id == current.user.id,
            )
        )
        return int(waiting or 0), int(mine or 0)

    async def list_conversations(
        self, current: CurrentUser, status_filter: str, mine: bool
    ) -> list[ConversationListItem]:
        query = select(Conversation).where(
            Conversation.company_id == current.company.id,
            Conversation.status.in_(STATUS_FILTERS[status_filter]),
        )
        if mine:
            query = query.where(Conversation.assigned_user_id == current.user.id)
        conversations = list(
            (
                await self.session.execute(
                    query.order_by(Conversation.last_message_at.desc()).limit(100)
                )
            ).scalars()
        )
        return await self._items(current, conversations)

    async def _items(
        self, current: CurrentUser, conversations: list[Conversation]
    ) -> list[ConversationListItem]:
        ids = [c.id for c in conversations]
        if not ids:
            return []
        last = await self.session.execute(
            select(Message.conversation_id, Message.content, Message.sender)
            .where(Message.conversation_id.in_(ids), Message.company_id == current.company.id)
            .ext(distinct_on(Message.conversation_id))
            .order_by(Message.conversation_id, Message.created_at.desc())
        )
        previews = {cid: (content, sender) for cid, content, sender in last}
        tickets = {
            t.conversation_id: t
            for t in (
                await self.session.execute(
                    select(Ticket).where(
                        Ticket.conversation_id.in_(ids), Ticket.company_id == current.company.id
                    )
                )
            ).scalars()
        }
        names = await self._names(
            current, {c.assigned_user_id for c in conversations if c.assigned_user_id}
        )
        items = []
        for c in conversations:
            preview = previews.get(c.id)
            ticket = tickets.get(c.id)
            items.append(
                ConversationListItem(
                    id=c.id,
                    status=c.status,
                    handover_reason=c.handover_reason,
                    assigned_user_id=c.assigned_user_id,
                    assignee_name=names.get(c.assigned_user_id) if c.assigned_user_id else None,
                    started_at=c.started_at,
                    last_message_at=c.last_message_at,
                    preview=preview[0][:160] if preview else None,
                    preview_sender=preview[1].value if preview else None,
                    ticket=TicketBrief(
                        id=ticket.id,
                        number=ticket.number,
                        status=ticket.status,
                        subject=ticket.subject,
                    )
                    if ticket
                    else None,
                )
            )
        return items

    async def detail(
        self, current: CurrentUser, conversation_id: uuid.UUID
    ) -> tuple[ConversationListItem, list[dict[str, Any]], TicketOut | None]:
        conversation = await self._conversation(current, conversation_id)
        [item] = await self._items(current, [conversation])
        messages = list(
            (
                await self.session.execute(
                    select(Message)
                    .where(
                        Message.conversation_id == conversation.id,
                        Message.company_id == current.company.id,
                    )
                    .order_by(Message.created_at, Message.id)
                )
            ).scalars()
        )
        sources = list(
            (
                await self.session.execute(
                    select(MessageSource).where(
                        MessageSource.message_id.in_([m.id for m in messages]),
                        MessageSource.company_id == current.company.id,
                    )
                )
            ).scalars()
        )
        by_message: dict[uuid.UUID, list[MessageSource]] = {}
        for source in sources:
            by_message.setdefault(source.message_id, []).append(source)
        names = await self._names(current, {m.sender_user_id for m in messages if m.sender_user_id})
        payloads = []
        for message in messages:
            payload = message_payload(message, by_message.get(message.id))
            # Operators also see how well the sources matched and who answered.
            payload["sources"] = [
                {"title": s.title, "page": s.page, "score": round(s.score, 4)}
                for s in sorted(by_message.get(message.id, []), key=lambda s: s.rank)
            ]
            payload["author_name"] = (
                names.get(message.sender_user_id) if message.sender_user_id else None
            )
            payloads.append(payload)
        ticket = await self._ticket(current, conversation.id)
        await self.session.commit()  # release the row lock taken for consistency
        return item, payloads, await self.ticket_out(current, ticket) if ticket else None

    # --- actions -------------------------------------------------------------------------

    async def takeover(
        self, current: CurrentUser, conversation_id: uuid.UUID
    ) -> list[dict[str, Any]]:
        conversation = await self._conversation(current, conversation_id)
        if conversation.status == ConversationStatus.CLOSED:
            raise Conflict("Conversation closed", code="conversation_closed")
        return await self._take(current, conversation)

    async def _take(self, current: CurrentUser, conversation: Conversation) -> list[dict[str, Any]]:
        changed = conversation.status != ConversationStatus.HUMAN
        ticket = await ensure_ticket(
            self.session,
            conversation,
            reason=conversation.handover_reason or "operator_takeover",
            subject="Übernahme durch das Team",
        )
        ticket.status = TicketStatus.PENDING
        ticket.assignee_id = current.user.id
        conversation.status = ConversationStatus.HUMAN
        conversation.assigned_user_id = current.user.id
        messages = [self._system(conversation, TAKEOVER_TEXT)] if changed else []
        audit.record(
            self.session,
            company_id=current.company.id,
            actor_user_id=current.user.id,
            action="conversation.taken_over",
            entity_type="conversation",
            entity_id=conversation.id,
        )
        return await self._finish(conversation, messages, status_changed=True)

    async def reply(
        self, current: CurrentUser, conversation_id: uuid.UUID, content: str
    ) -> list[dict[str, Any]]:
        conversation = await self._conversation(current, conversation_id)
        if conversation.status == ConversationStatus.CLOSED:
            raise Conflict("Conversation closed", code="conversation_closed")
        payloads: list[dict[str, Any]] = []
        if (
            conversation.status != ConversationStatus.HUMAN
            or conversation.assigned_user_id != current.user.id
        ):
            # Replying implies taking over (avoids the bot answering in parallel).
            payloads += await self._take(current, conversation)
            conversation = await self._conversation(current, conversation_id)
        message = self.conversations._add_message(
            conversation, MessageSender.OPERATOR, content, sender_user_id=current.user.id
        )
        return payloads + await self._finish(conversation, [message], status_changed=False)

    async def release(
        self, current: CurrentUser, conversation_id: uuid.UUID
    ) -> list[dict[str, Any]]:
        """Back to the assistant, e.g. after the question has been answered."""
        conversation = await self._conversation(current, conversation_id)
        if conversation.status == ConversationStatus.CLOSED:
            raise Conflict("Conversation closed", code="conversation_closed")
        await self._resolve_ticket(current, conversation.id)
        conversation.status = ConversationStatus.BOT
        conversation.assigned_user_id = None
        messages = [self._system(conversation, RELEASE_TEXT)]
        audit.record(
            self.session,
            company_id=current.company.id,
            actor_user_id=current.user.id,
            action="conversation.released",
            entity_type="conversation",
            entity_id=conversation.id,
        )
        return await self._finish(conversation, messages, status_changed=True)

    async def close(self, current: CurrentUser, conversation_id: uuid.UUID) -> list[dict[str, Any]]:
        conversation = await self._conversation(current, conversation_id)
        if conversation.status == ConversationStatus.CLOSED:
            return []
        await self._resolve_ticket(current, conversation.id)
        messages = [self._system(conversation, CLOSE_TEXT)]
        conversation.status = ConversationStatus.CLOSED
        conversation.closed_at = _now()
        audit.record(
            self.session,
            company_id=current.company.id,
            actor_user_id=current.user.id,
            action="conversation.closed",
            entity_type="conversation",
            entity_id=conversation.id,
        )
        return await self._finish(conversation, messages, status_changed=True)

    async def _resolve_ticket(self, current: CurrentUser, conversation_id: uuid.UUID) -> None:
        ticket = await self._ticket(current, conversation_id)
        if ticket is not None and ticket.status != TicketStatus.RESOLVED:
            ticket.status = TicketStatus.RESOLVED
            ticket.resolved_at = _now()

    # --- tickets -------------------------------------------------------------------------

    async def ticket_out(
        self, current: CurrentUser, ticket: Ticket, *, with_notes: bool = True
    ) -> TicketOut:
        notes: list[TicketNote] = []
        if with_notes:
            notes = list(
                (
                    await self.session.execute(
                        select(TicketNote)
                        .where(
                            TicketNote.ticket_id == ticket.id,
                            TicketNote.company_id == current.company.id,
                        )
                        .order_by(TicketNote.created_at)
                    )
                ).scalars()
            )
        ids = {n.author_id for n in notes if n.author_id}
        if ticket.assignee_id:
            ids.add(ticket.assignee_id)
        names = await self._names(current, ids)
        return TicketOut(
            id=ticket.id,
            number=ticket.number,
            status=ticket.status,
            subject=ticket.subject,
            reason=ticket.reason,
            assignee_id=ticket.assignee_id,
            assignee_name=names.get(ticket.assignee_id) if ticket.assignee_id else None,
            conversation_id=ticket.conversation_id,
            created_at=ticket.created_at,
            updated_at=ticket.updated_at,
            resolved_at=ticket.resolved_at,
            notes=[
                NoteOut(
                    id=n.id,
                    content=n.content,
                    author_name=names.get(n.author_id) if n.author_id else None,
                    created_at=n.created_at,
                )
                for n in notes
            ],
        )

    async def list_tickets(
        self, current: CurrentUser, status: TicketStatus | None, mine: bool
    ) -> list[TicketOut]:
        query = (
            select(Ticket, Conversation.status)
            .join(Conversation, Conversation.id == Ticket.conversation_id)
            .where(Ticket.company_id == current.company.id)
        )
        if status is not None:
            query = query.where(Ticket.status == status)
        if mine:
            query = query.where(Ticket.assignee_id == current.user.id)
        rows = list(await self.session.execute(query.order_by(Ticket.number.desc()).limit(200)))
        names = await self._names(current, {t.assignee_id for t, _ in rows if t.assignee_id})
        return [
            TicketOut(
                id=t.id,
                number=t.number,
                status=t.status,
                subject=t.subject,
                reason=t.reason,
                assignee_id=t.assignee_id,
                assignee_name=names.get(t.assignee_id) if t.assignee_id else None,
                conversation_id=t.conversation_id,
                conversation_status=conv_status,
                created_at=t.created_at,
                updated_at=t.updated_at,
                resolved_at=t.resolved_at,
            )
            for t, conv_status in rows
        ]

    async def _get_ticket(self, current: CurrentUser, ticket_id: uuid.UUID) -> Ticket:
        ticket = (
            await self.session.execute(
                select(Ticket).where(
                    Ticket.id == ticket_id, Ticket.company_id == current.company.id
                )
            )
        ).scalar_one_or_none()
        if ticket is None:
            raise NotFound()
        return ticket

    async def update_ticket(
        self, current: CurrentUser, ticket_id: uuid.UUID, data: TicketUpdate
    ) -> TicketOut:
        ticket = await self._get_ticket(current, ticket_id)
        changes: dict[str, object] = {}
        if data.status is not None and data.status != ticket.status:
            ticket.status = data.status
            ticket.resolved_at = _now() if data.status == TicketStatus.RESOLVED else None
            changes["status"] = data.status.value
        if "assignee_id" in data.model_fields_set:
            if data.assignee_id is not None:
                assignee = (
                    await self.session.execute(
                        select(User).where(
                            User.id == data.assignee_id,
                            User.company_id == current.company.id,
                            User.is_active.is_(True),
                        )
                    )
                ).scalar_one_or_none()
                if assignee is None:
                    raise InvalidAssignee()
            ticket.assignee_id = data.assignee_id
            changes["assignee"] = True
        if data.subject is not None:
            ticket.subject = data.subject
            changes["subject"] = True
        if changes:
            audit.record(
                self.session,
                company_id=current.company.id,
                actor_user_id=current.user.id,
                action="ticket.updated",
                entity_type="ticket",
                entity_id=ticket.id,
                meta=changes,
            )
            await self.session.commit()
            await self.bus.publish(
                inbox_topic(current.company.id),
                {"type": "ticket", "data": {"id": str(ticket.id), "status": ticket.status.value}},
            )
        await self.session.refresh(ticket)
        return await self.ticket_out(current, ticket)

    async def add_note(self, current: CurrentUser, ticket_id: uuid.UUID, content: str) -> TicketOut:
        ticket = await self._get_ticket(current, ticket_id)
        self.session.add(
            TicketNote(
                company_id=current.company.id,
                ticket_id=ticket.id,
                author_id=current.user.id,
                content=content,
            )
        )
        await self.session.commit()
        await self.session.refresh(ticket)
        return await self.ticket_out(current, ticket)

    async def ticket_detail(self, current: CurrentUser, ticket_id: uuid.UUID) -> TicketOut:
        return await self.ticket_out(current, await self._get_ticket(current, ticket_id))
