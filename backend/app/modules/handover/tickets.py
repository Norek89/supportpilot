"""Ticket and knowledge-gap bookkeeping shared by the widget flow and the operator inbox."""

import uuid

from sqlalchemy import select, update

from app.db import TenantSession
from app.modules.chat.models import Conversation
from app.modules.handover.models import KnowledgeGap, Ticket, TicketStatus
from app.modules.tenancy.models import Company

# Handover reasons that reveal missing knowledge (not: visitor asked for a human, outages).
GAP_REASONS = frozenset({"low_score", "no_knowledge", "model_declined"})


async def next_ticket_number(session: TenantSession, company_id: uuid.UUID) -> int:
    """Atomic per-company counter (row lock on the company for the rest of the transaction)."""
    number = await session.scalar(
        update(Company)
        .where(Company.id == company_id)
        .values(ticket_counter=Company.ticket_counter + 1)
        .returning(Company.ticket_counter)
        .execution_options(synchronize_session=False)
    )
    assert number is not None  # noqa: S101 - the company row exists (FK)
    return int(number)


async def ensure_ticket(
    session: TenantSession, conversation: Conversation, *, reason: str, subject: str
) -> Ticket:
    """Returns the conversation's ticket; creates it, or reopens it if it was resolved."""
    ticket = (
        await session.execute(
            select(Ticket).where(
                Ticket.conversation_id == conversation.id,
                Ticket.company_id == conversation.company_id,
            )
        )
    ).scalar_one_or_none()
    if ticket is None:
        ticket = Ticket(
            company_id=conversation.company_id,
            conversation_id=conversation.id,
            number=await next_ticket_number(session, conversation.company_id),
            subject=(subject.strip() or "Anfrage über Website-Chat")[:200],
            reason=reason,
        )
        session.add(ticket)
    elif ticket.status == TicketStatus.RESOLVED:
        ticket.status = TicketStatus.OPEN
        ticket.resolved_at = None
        ticket.reason = reason
    return ticket


def record_gap(
    session: TenantSession,
    conversation: Conversation,
    *,
    question: str,
    reason: str,
    top_score: float | None,
    message_id: uuid.UUID | None,
) -> None:
    if reason not in GAP_REASONS:
        return
    session.add(
        KnowledgeGap(
            company_id=conversation.company_id,
            conversation_id=conversation.id,
            message_id=message_id,
            question=question[:2000],
            reason=reason,
            top_score=top_score,
        )
    )
