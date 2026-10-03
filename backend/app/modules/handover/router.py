import uuid
from typing import Literal

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse

from app.config import Settings, get_settings
from app.core.rate_limit import get_rate_limiter
from app.db import TenantSession, get_session
from app.modules.auth.deps import CurrentUser, require_staff
from app.modules.chat.schemas import MessagesOut
from app.modules.handover.models import TicketStatus
from app.modules.handover.schemas import (
    Agent,
    AgentList,
    ConversationDetail,
    ConversationList,
    InboxSummary,
    NoteIn,
    OperatorReply,
    TicketList,
    TicketOut,
    TicketUpdate,
)
from app.modules.handover.service import InboxService
from app.providers.registry import Providers, get_providers
from app.realtime.bus import EventBus, get_event_bus, inbox_topic
from app.realtime.sse import sse_response

router = APIRouter(tags=["inbox"])


def get_inbox(
    session: TenantSession = Depends(get_session),
    providers: Providers = Depends(get_providers),
    settings: Settings = Depends(get_settings),
    bus: EventBus = Depends(get_event_bus),
) -> InboxService:
    return InboxService(session, providers, settings, bus)


# --- conversations -----------------------------------------------------------------------


@router.get("/inbox/summary", response_model=InboxSummary)
async def summary(
    current: CurrentUser = Depends(require_staff), inbox: InboxService = Depends(get_inbox)
) -> InboxSummary:
    waiting, mine = await inbox.summary(current)
    return InboxSummary(waiting=waiting, mine=mine)


@router.get("/inbox/agents", response_model=AgentList)
async def agents(
    current: CurrentUser = Depends(require_staff), inbox: InboxService = Depends(get_inbox)
) -> AgentList:
    """Active team members that tickets can be assigned to (names only)."""
    return AgentList(items=[Agent(id=i, name=n) for i, n in await inbox.agents(current)])


@router.get("/inbox/conversations", response_model=ConversationList)
async def list_conversations(
    status: Literal["waiting", "active", "bot", "closed", "all"] = "waiting",
    mine: bool = False,
    current: CurrentUser = Depends(require_staff),
    inbox: InboxService = Depends(get_inbox),
) -> ConversationList:
    return ConversationList(items=await inbox.list_conversations(current, status, mine))


@router.get("/inbox/conversations/{conversation_id}", response_model=ConversationDetail)
async def conversation_detail(
    conversation_id: uuid.UUID,
    current: CurrentUser = Depends(require_staff),
    inbox: InboxService = Depends(get_inbox),
) -> ConversationDetail:
    item, messages, ticket = await inbox.detail(current, conversation_id)
    return ConversationDetail(conversation=item, messages=messages, ticket=ticket)


@router.post("/inbox/conversations/{conversation_id}/takeover", response_model=MessagesOut)
async def takeover(
    conversation_id: uuid.UUID,
    current: CurrentUser = Depends(require_staff),
    inbox: InboxService = Depends(get_inbox),
) -> MessagesOut:
    return MessagesOut(items=await inbox.takeover(current, conversation_id))


@router.post(
    "/inbox/conversations/{conversation_id}/messages", response_model=MessagesOut, status_code=201
)
async def reply(
    conversation_id: uuid.UUID,
    data: OperatorReply,
    current: CurrentUser = Depends(require_staff),
    inbox: InboxService = Depends(get_inbox),
) -> MessagesOut:
    await get_rate_limiter().check(
        "operator_reply", str(current.user.id), limit=120, window_seconds=60
    )
    return MessagesOut(items=await inbox.reply(current, conversation_id, data.content))


@router.post("/inbox/conversations/{conversation_id}/release", response_model=MessagesOut)
async def release(
    conversation_id: uuid.UUID,
    current: CurrentUser = Depends(require_staff),
    inbox: InboxService = Depends(get_inbox),
) -> MessagesOut:
    return MessagesOut(items=await inbox.release(current, conversation_id))


@router.post("/inbox/conversations/{conversation_id}/close", response_model=MessagesOut)
async def close(
    conversation_id: uuid.UUID,
    current: CurrentUser = Depends(require_staff),
    inbox: InboxService = Depends(get_inbox),
) -> MessagesOut:
    return MessagesOut(items=await inbox.close(current, conversation_id))


@router.get("/inbox/stream")
async def stream(
    current: CurrentUser = Depends(require_staff),
    session: TenantSession = Depends(get_session),
    bus: EventBus = Depends(get_event_bus),
    settings: Settings = Depends(get_settings),
) -> StreamingResponse:
    """Live events for the company's operators (messages, status changes, tickets)."""
    company_id = current.company.id
    await session.close()  # long-lived stream: release the database connection
    return sse_response(bus, inbox_topic(company_id), settings)


# --- tickets -----------------------------------------------------------------------------


@router.get("/tickets", response_model=TicketList)
async def list_tickets(
    status: TicketStatus | None = Query(default=None),
    mine: bool = False,
    current: CurrentUser = Depends(require_staff),
    inbox: InboxService = Depends(get_inbox),
) -> TicketList:
    return TicketList(items=await inbox.list_tickets(current, status, mine))


@router.get("/tickets/{ticket_id}", response_model=TicketOut)
async def ticket_detail(
    ticket_id: uuid.UUID,
    current: CurrentUser = Depends(require_staff),
    inbox: InboxService = Depends(get_inbox),
) -> TicketOut:
    return await inbox.ticket_detail(current, ticket_id)


@router.patch("/tickets/{ticket_id}", response_model=TicketOut)
async def update_ticket(
    ticket_id: uuid.UUID,
    data: TicketUpdate,
    current: CurrentUser = Depends(require_staff),
    inbox: InboxService = Depends(get_inbox),
) -> TicketOut:
    return await inbox.update_ticket(current, ticket_id, data)


@router.post("/tickets/{ticket_id}/notes", response_model=TicketOut, status_code=201)
async def add_note(
    ticket_id: uuid.UUID,
    data: NoteIn,
    current: CurrentUser = Depends(require_staff),
    inbox: InboxService = Depends(get_inbox),
) -> TicketOut:
    return await inbox.add_note(current, ticket_id, data.content)
