"""In-app search across conversations, tickets, documents and FAQ of the own company.

Runs in the tenant session (RLS) and filters by ``company_id`` explicitly as well. Plain
case-insensitive substring matching (ILIKE) is enough for the data volume of a single company;
wildcards in the query are escaped so they match literally.
"""

import re
import uuid
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import ColumnElement, func, or_, select

from app.db import TenantSession
from app.modules.chat.models import Conversation, Message, MessageSender
from app.modules.handover.models import Ticket
from app.modules.knowledge.models import Document, FaqItem

MIN_QUERY = 2
PER_GROUP = 5
SNIPPET_RADIUS = 60
_TICKET_NUMBER = re.compile(r"^#?(\d{1,9})$")


@dataclass(frozen=True, slots=True)
class Hit:
    id: uuid.UUID
    title: str
    snippet: str | None
    at: datetime | None
    # Conversation to open (conversations and tickets).
    conversation_id: uuid.UUID | None = None


@dataclass(frozen=True, slots=True)
class SearchResult:
    conversations: list[Hit]
    tickets: list[Hit]
    documents: list[Hit]
    faq: list[Hit]


def _pattern(query: str) -> str:
    escaped = query.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def snippet(text: str, query: str) -> str:
    """Excerpt around the first match, with ellipses where text was cut."""
    index = text.lower().find(query.lower())
    if index < 0:
        return text[: SNIPPET_RADIUS * 2] + ("…" if len(text) > SNIPPET_RADIUS * 2 else "")
    start = max(0, index - SNIPPET_RADIUS)
    end = min(len(text), index + len(query) + SNIPPET_RADIUS)
    return ("…" if start else "") + text[start:end].strip() + ("…" if end < len(text) else "")


class SearchService:
    def __init__(self, session: TenantSession) -> None:
        self.session = session

    async def search(self, company_id: uuid.UUID, query: str) -> SearchResult:
        query = query.strip()
        if len(query) < MIN_QUERY:
            return SearchResult([], [], [], [])
        pattern = _pattern(query)
        return SearchResult(
            conversations=await self._conversations(company_id, query, pattern),
            tickets=await self._tickets(company_id, query, pattern),
            documents=await self._documents(company_id, pattern),
            faq=await self._faq(company_id, query, pattern),
        )

    async def _conversations(self, cid: uuid.UUID, query: str, pattern: str) -> list[Hit]:
        # Latest matching message per conversation, newest conversations first.
        latest = (
            select(Message.conversation_id, func.max(Message.created_at).label("at"))
            .where(
                Message.company_id == cid,
                Message.sender != MessageSender.SYSTEM,
                Message.content.ilike(pattern, escape="\\"),
            )
            .group_by(Message.conversation_id)
            .order_by(func.max(Message.created_at).desc())
            .limit(PER_GROUP)
            .subquery()
        )
        rows = await self.session.execute(
            select(
                Message.conversation_id,
                Message.content,
                Message.created_at,
                Ticket.number,
                Ticket.subject,
            )
            .join(
                latest,
                (Message.conversation_id == latest.c.conversation_id)
                & (Message.created_at == latest.c.at),
            )
            .join(Conversation, Conversation.id == Message.conversation_id)
            .outerjoin(
                Ticket,
                (Ticket.conversation_id == Message.conversation_id) & (Ticket.company_id == cid),
            )
            .where(Message.company_id == cid, Conversation.company_id == cid)
            .order_by(Message.created_at.desc())
        )
        hits: dict[uuid.UUID, Hit] = {}
        for conversation_id, content, at, number, subject in rows:
            if conversation_id in hits:
                continue  # two matching messages with the same timestamp
            hits[conversation_id] = Hit(
                id=conversation_id,
                title=f"#{number} {subject}" if number else snippet(content, query)[:80],
                snippet=snippet(content, query),
                at=at,
                conversation_id=conversation_id,
            )
        return list(hits.values())

    async def _tickets(self, cid: uuid.UUID, query: str, pattern: str) -> list[Hit]:
        conditions: list[ColumnElement[bool]] = [Ticket.subject.ilike(pattern, escape="\\")]
        number = _TICKET_NUMBER.match(query)
        if number:
            conditions.append(Ticket.number == int(number.group(1)))
        rows = await self.session.execute(
            select(Ticket)
            .where(Ticket.company_id == cid, or_(*conditions))
            .order_by(Ticket.created_at.desc())
            .limit(PER_GROUP)
        )
        return [
            Hit(
                id=t.id,
                title=f"#{t.number} {t.subject}",
                snippet=None,
                at=t.created_at,
                conversation_id=t.conversation_id,
            )
            for t in rows.scalars()
        ]

    async def _documents(self, cid: uuid.UUID, pattern: str) -> list[Hit]:
        rows = await self.session.execute(
            select(Document)
            .where(
                Document.company_id == cid,
                or_(
                    Document.title.ilike(pattern, escape="\\"),
                    Document.original_filename.ilike(pattern, escape="\\"),
                ),
            )
            .order_by(Document.created_at.desc())
            .limit(PER_GROUP)
        )
        return [
            Hit(id=d.id, title=d.title, snippet=d.original_filename, at=d.created_at)
            for d in rows.scalars()
        ]

    async def _faq(self, cid: uuid.UUID, query: str, pattern: str) -> list[Hit]:
        rows = await self.session.execute(
            select(FaqItem)
            .where(
                FaqItem.company_id == cid,
                or_(
                    FaqItem.question.ilike(pattern, escape="\\"),
                    FaqItem.answer.ilike(pattern, escape="\\"),
                ),
            )
            .order_by(FaqItem.created_at.desc())
            .limit(PER_GROUP)
        )
        return [
            Hit(id=f.id, title=f.question, snippet=snippet(f.answer, query), at=f.created_at)
            for f in rows.scalars()
        ]
