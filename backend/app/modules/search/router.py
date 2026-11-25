import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel

from app.core.rate_limit import get_rate_limiter
from app.db import TenantSession, get_session
from app.modules.auth.deps import CurrentUser, require_staff
from app.modules.notifications.service import Notification, NotificationService
from app.modules.search.service import Hit, SearchService

router = APIRouter(tags=["search"])


class HitOut(BaseModel):
    id: uuid.UUID
    title: str
    snippet: str | None
    at: datetime | None
    conversation_id: uuid.UUID | None


class SearchOut(BaseModel):
    conversations: list[HitOut]
    tickets: list[HitOut]
    documents: list[HitOut]
    faq: list[HitOut]


class NotificationOut(BaseModel):
    id: str
    kind: str
    title: str
    number: int | None
    at: datetime
    conversation_id: uuid.UUID | None
    unread: bool


class NotificationsOut(BaseModel):
    items: list[NotificationOut]
    unread: int


def _hits(hits: list[Hit]) -> list[HitOut]:
    return [
        HitOut(
            id=h.id, title=h.title, snippet=h.snippet, at=h.at, conversation_id=h.conversation_id
        )
        for h in hits
    ]


@router.get("/search", response_model=SearchOut)
async def search(
    q: str = Query(min_length=1, max_length=100),
    current: CurrentUser = Depends(require_staff),
    session: TenantSession = Depends(get_session),
) -> SearchOut:
    """Search conversations, tickets, documents and FAQ of the own company."""
    await get_rate_limiter().check("search", str(current.user.id), limit=120, window_seconds=60)
    result = await SearchService(session).search(current.company.id, q)
    return SearchOut(
        conversations=_hits(result.conversations),
        tickets=_hits(result.tickets),
        documents=_hits(result.documents),
        faq=_hits(result.faq),
    )


def _notifications_out(items: list[Notification]) -> NotificationsOut:
    return NotificationsOut(
        items=[
            NotificationOut(
                id=n.id,
                kind=n.kind,
                title=n.title,
                number=n.number,
                at=n.at,
                conversation_id=n.conversation_id,
                unread=n.unread,
            )
            for n in items
        ],
        unread=sum(1 for n in items if n.unread),
    )


@router.get("/notifications", response_model=NotificationsOut)
async def notifications(
    current: CurrentUser = Depends(require_staff),
    session: TenantSession = Depends(get_session),
) -> NotificationsOut:
    return _notifications_out(await NotificationService(session).list(current))


@router.post("/notifications/seen", response_model=NotificationsOut)
async def mark_notifications_seen(
    current: CurrentUser = Depends(require_staff),
    session: TenantSession = Depends(get_session),
) -> NotificationsOut:
    """Marks all current notifications as read."""
    service = NotificationService(session)
    await service.mark_seen(current)
    return _notifications_out(await service.list(current))
