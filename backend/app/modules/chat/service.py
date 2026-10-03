"""Channel-independent conversation logic: store messages, answer with RAG or hand over."""

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select

from app.channels.base import adapter_for
from app.config import Settings
from app.core.errors import Conflict
from app.core.logging import get_logger
from app.core.security import generate_token, hash_token
from app.db import TenantSession
from app.modules.billing.service import BillingService
from app.modules.chat.models import (
    Channel,
    Conversation,
    ConversationStatus,
    Message,
    MessageSender,
    MessageSource,
)
from app.modules.handover.tickets import ensure_ticket, record_gap
from app.modules.rag.service import AnswerStatus, HandoverReason, RagService
from app.modules.tenancy.models import Company
from app.providers.registry import Providers
from app.realtime.bus import EventBus, inbox_topic

log = get_logger(__name__)

HANDOVER_TEXT = {
    "de": (
        "Dazu habe ich leider keine gesicherte Information. Ich leite Ihre Anfrage an unser "
        "Team weiter – eine Mitarbeiterin oder ein Mitarbeiter meldet sich hier im Chat."
    ),
    "en": (
        "I'm afraid I don't have reliable information on that. I'm passing your request on to "
        "our team – a colleague will reply here in the chat."
    ),
}
LIMIT_HANDOVER_TEXT = {
    "de": (
        "Vielen Dank für Ihre Nachricht. Ich leite sie an unser Team weiter – eine Mitarbeiterin "
        "oder ein Mitarbeiter meldet sich hier im Chat."
    ),
    "en": (
        "Thank you for your message. I am passing it on to our team – a colleague will reply "
        "here in the chat."
    ),
}
REQUESTED_HANDOVER_TEXT = {
    "de": "Gern. Ich habe Ihre Anfrage an unser Team weitergeleitet – bitte bleiben Sie im Chat.",
    "en": "Of course. I have passed your request on to our team – please stay in the chat.",
}


def message_payload(message: Message, sources: list[MessageSource] | None = None) -> dict[str, Any]:
    """What the widget receives. Never contains internal scores, models or tenant data."""
    return {
        "id": str(message.id),
        "sender": message.sender.value,
        "content": message.content,
        "created_at": message.created_at.isoformat() if message.created_at else None,
        "handover": message.handover_reason is not None,
        "sources": [
            {"title": s.title, "page": s.page} for s in sorted(sources or [], key=lambda s: s.rank)
        ],
    }


class ConversationService:
    def __init__(
        self, session: TenantSession, providers: Providers, settings: Settings, bus: EventBus
    ) -> None:
        self.session = session
        self.providers = providers
        self.settings = settings
        self.bus = bus

    async def start(self, channel: Channel, locale: str) -> tuple[Conversation, str]:
        """Creates a conversation and returns it with the visitor's secret token (once)."""
        raw = generate_token()
        conversation = Conversation(
            company_id=channel.company_id,
            channel_id=channel.id,
            visitor_token_hash=hash_token(raw),
            locale=locale if locale in HANDOVER_TEXT else "de",
        )
        self.session.add(conversation)
        await self.session.commit()
        log.info("conversation_started", conversation_id=str(conversation.id))
        return conversation, raw

    async def history(self, conversation: Conversation) -> list[dict[str, Any]]:
        messages = list(
            (
                await self.session.execute(
                    select(Message)
                    .where(
                        Message.conversation_id == conversation.id,
                        Message.company_id == conversation.company_id,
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
                        MessageSource.company_id == conversation.company_id,
                    )
                )
            ).scalars()
        )
        by_message: dict[uuid.UUID, list[MessageSource]] = {}
        for source in sources:
            by_message.setdefault(source.message_id, []).append(source)
        return [message_payload(m, by_message.get(m.id)) for m in messages]

    def _add_message(
        self, conversation: Conversation, sender: MessageSender, content: str, **fields: Any
    ) -> Message:
        message = Message(
            id=uuid.uuid4(),
            company_id=conversation.company_id,
            conversation_id=conversation.id,
            sender=sender,
            content=content,
            created_at=datetime.now(UTC),
            **fields,
        )
        self.session.add(message)
        conversation.last_message_at = message.created_at
        return message

    async def visitor_message(
        self, conversation: Conversation, channel: Channel, company: Company, text: str
    ) -> list[dict[str, Any]]:
        if conversation.status == ConversationStatus.CLOSED:
            raise Conflict("Conversation closed", code="conversation_closed")

        status_before = conversation.status
        visitor = self._add_message(conversation, MessageSender.VISITOR, text)
        created: list[tuple[Message, list[MessageSource]]] = [(visitor, [])]

        # Once a human is involved, the bot stays silent; the operator answers.
        if conversation.status == ConversationStatus.BOT and await BillingService(
            self.session, self.settings
        ).conversation_over_limit(conversation):
            # Monthly AI conversations of the plan used up: the team answers instead.
            created.append(
                (
                    await self._handover(
                        conversation, "plan_limit", LIMIT_HANDOVER_TEXT, subject=text
                    ),
                    [],
                )
            )
        elif conversation.status == ConversationStatus.BOT:
            result = await RagService(self.session, self.providers, self.settings).answer(
                company, text
            )
            await self.session.set_tenant(conversation.company_id)
            if result.status == AnswerStatus.ANSWERED and result.answer:
                bot = self._add_message(
                    conversation,
                    MessageSender.BOT,
                    result.answer,
                    top_score=result.top_score,
                    llm_model=result.model,
                    input_tokens=result.input_tokens,
                    output_tokens=result.output_tokens,
                )
                sources = [
                    MessageSource(
                        company_id=conversation.company_id,
                        message_id=bot.id,
                        chunk_id=s.chunk_id,
                        document_id=s.document_id,
                        faq_item_id=s.faq_item_id,
                        rank=rank,
                        score=s.score,
                        title=s.title[:300],
                        page=s.page,
                        snippet=s.content[:500],
                    )
                    for rank, s in enumerate(result.sources, start=1)
                ]
                self.session.add_all(sources)
                created.append((bot, sources))
            else:
                reason = (result.reason or HandoverReason.NO_KNOWLEDGE).value
                record_gap(
                    self.session,
                    conversation,
                    question=text,
                    reason=reason,
                    top_score=result.top_score,
                    message_id=visitor.id,
                )
                created.append(
                    (await self._handover(conversation, reason, HANDOVER_TEXT, subject=text), [])
                )

        await self.session.commit()
        payloads = [message_payload(m, s) for m, s in created]
        await self.publish(conversation, channel, payloads, conversation.status != status_before)
        return payloads

    async def request_human(
        self, conversation: Conversation, channel: Channel
    ) -> list[dict[str, Any]]:
        if conversation.status == ConversationStatus.CLOSED:
            raise Conflict("Conversation closed", code="conversation_closed")
        if conversation.status != ConversationStatus.BOT:
            return []  # already with the team
        last_question = await self.session.scalar(
            select(Message.content)
            .where(
                Message.conversation_id == conversation.id,
                Message.company_id == conversation.company_id,
                Message.sender == MessageSender.VISITOR,
            )
            .order_by(Message.created_at.desc())
            .limit(1)
        )
        message = await self._handover(
            conversation,
            "visitor_request",
            REQUESTED_HANDOVER_TEXT,
            subject=last_question or "Rückfrage über Website-Chat",
        )
        await self.session.commit()
        payloads = [message_payload(message)]
        await self.publish(conversation, channel, payloads, status_changed=True)
        return payloads

    async def _handover(
        self, conversation: Conversation, reason: str, texts: dict[str, str], *, subject: str
    ) -> Message:
        conversation.status = ConversationStatus.WAITING_FOR_HUMAN
        conversation.handover_reason = reason
        conversation.assigned_user_id = None
        await ensure_ticket(self.session, conversation, reason=reason, subject=subject)
        log.info("conversation_handover", conversation_id=str(conversation.id), reason=reason)
        return self._add_message(
            conversation,
            MessageSender.SYSTEM,
            texts.get(conversation.locale, texts["de"]),
            handover_reason=reason,
        )

    async def publish(
        self,
        conversation: Conversation,
        channel: Channel,
        payloads: list[dict[str, Any]],
        status_changed: bool,
    ) -> None:
        """Deliver to the customer's channel and notify the company's operators."""
        await adapter_for(channel.channel_type, self.bus).deliver(conversation, payloads)
        topic = inbox_topic(conversation.company_id)
        for payload in payloads:
            await self.bus.publish(
                topic,
                {
                    "type": "message",
                    "data": {"conversation_id": str(conversation.id), "message": payload},
                },
            )
        if status_changed:
            await self.bus.publish(
                topic, {"type": "conversation", "data": conversation_summary(conversation)}
            )


def conversation_summary(conversation: Conversation) -> dict[str, Any]:
    return {
        "id": str(conversation.id),
        "status": conversation.status.value,
        "assigned_user_id": (
            str(conversation.assigned_user_id) if conversation.assigned_user_id else None
        ),
        "handover_reason": conversation.handover_reason,
        "last_message_at": conversation.last_message_at.isoformat()
        if conversation.last_message_at
        else None,
    }
