"""Public API used by the embeddable widget on customer websites.

No cookies are involved: the tenant comes from the public widget key, the conversation is
proven by a bearer token that only the visitor's browser tab knows. Access is further limited
to the origins the company allowed, and by rate limits.
"""

import json
import time
import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass

from fastapi import APIRouter, Depends, Header, Query, Request, status
from fastapi.responses import StreamingResponse
from sqlalchemy import func, select

from app.config import Settings, get_settings
from app.core.errors import Forbidden, NotFound, Unauthorized
from app.core.rate_limit import client_ip, get_rate_limiter
from app.core.security import hash_token
from app.db import TenantSession, get_session
from app.modules.chat.models import Channel, Conversation
from app.modules.chat.schemas import (
    ConversationStarted,
    MessagesOut,
    StartConversation,
    VisitorMessageIn,
    WidgetConfigOut,
    WidgetSettings,
)
from app.modules.chat.service import ConversationService
from app.modules.tenancy.models import Company, CompanyStatus
from app.providers.registry import Providers, get_providers
from app.realtime.bus import EventBus, conversation_topic, get_event_bus

router = APIRouter(prefix="/widget", tags=["widget"])


class WidgetUnavailable(NotFound):
    code = "widget_unavailable"
    message = "Chat is not available"


@dataclass(frozen=True, slots=True)
class WidgetContext:
    channel: Channel
    company: Company


def check_origin(request: Request, channel: Channel, settings: Settings) -> None:
    """Only the company's own websites (and the app itself, for previews) may use the widget."""
    origin = request.headers.get("origin")
    if origin is None:
        # Browsers always send Origin on cross-site requests; its absence is only acceptable
        # for same-origin calls (admin preview), which the browser marks itself.
        if request.headers.get("sec-fetch-site") == "same-origin":
            return
        raise Forbidden("Origin not allowed", code="origin_not_allowed")
    allowed = {o.lower() for o in channel.allowed_origins}
    allowed.add(settings.frontend_url.rstrip("/").lower())
    if origin.lower() not in allowed:
        raise Forbidden("Origin not allowed", code="origin_not_allowed")


async def _load_context(
    session: TenantSession, company_id: uuid.UUID | None, channel_filter: object
) -> WidgetContext:
    if company_id is None:
        raise WidgetUnavailable()
    await session.set_tenant(company_id)
    channel = (await session.execute(select(Channel).where(channel_filter))).scalar_one_or_none()  # type: ignore[arg-type]
    company = await session.get(Company, company_id)
    if (
        channel is None
        or company is None
        or not channel.is_enabled
        or company.status != CompanyStatus.ACTIVE
    ):
        raise WidgetUnavailable()
    return WidgetContext(channel=channel, company=company)


async def context_for_key(
    key: str, request: Request, session: TenantSession, settings: Settings
) -> WidgetContext:
    company_id = await session.scalar(select(func.widget_company_for_key(key)))
    context = await _load_context(session, company_id, Channel.public_key == key)
    check_origin(request, context.channel, settings)
    return context


@dataclass(frozen=True, slots=True)
class VisitorContext:
    widget: WidgetContext
    conversation: Conversation


async def get_visitor(
    conversation_id: uuid.UUID,
    request: Request,
    authorization: str | None = Header(default=None),
    session: TenantSession = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> VisitorContext:
    token = (authorization or "").removeprefix("Bearer ").strip()
    if not token:
        raise Unauthorized()
    company_id = await session.scalar(
        select(func.widget_company_for_conversation(conversation_id, hash_token(token)))
    )
    if company_id is None:
        raise Unauthorized(code="conversation_invalid")
    await session.set_tenant(company_id)
    conversation = await session.get(Conversation, conversation_id)
    if conversation is None:
        raise Unauthorized(code="conversation_invalid")
    widget = await _load_context(session, company_id, Channel.id == conversation.channel_id)
    check_origin(request, widget.channel, settings)
    return VisitorContext(widget=widget, conversation=conversation)


def get_conversation_service(
    session: TenantSession = Depends(get_session),
    providers: Providers = Depends(get_providers),
    settings: Settings = Depends(get_settings),
    bus: EventBus = Depends(get_event_bus),
) -> ConversationService:
    return ConversationService(session, providers, settings, bus)


# --- endpoints ---------------------------------------------------------------------------


@router.get("/config", response_model=WidgetConfigOut)
async def widget_config(
    request: Request,
    key: str = Query(min_length=10, max_length=64, pattern=r"^wk_[A-Za-z0-9_-]+$"),
    session: TenantSession = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> WidgetConfigOut:
    await get_rate_limiter().check(
        "widget_config", client_ip(request), limit=120, window_seconds=60
    )
    context = await context_for_key(key, request, session, settings)
    look = WidgetSettings.model_validate(context.channel.settings or {})
    return WidgetConfigOut(
        title=look.title,
        greeting=look.greeting,
        color=look.color,
        position=look.position,
        privacy_url=look.privacy_url,
        locale=context.company.default_locale.value,
    )


@router.post(
    "/conversations", response_model=ConversationStarted, status_code=status.HTTP_201_CREATED
)
async def start_conversation(
    data: StartConversation,
    request: Request,
    session: TenantSession = Depends(get_session),
    settings: Settings = Depends(get_settings),
    service: ConversationService = Depends(get_conversation_service),
) -> ConversationStarted:
    limiter = get_rate_limiter()
    await limiter.check("widget_start_ip", client_ip(request), limit=20, window_seconds=3600)
    context = await context_for_key(data.key, request, session, settings)
    await limiter.check(
        "widget_start_channel", str(context.channel.id), limit=2000, window_seconds=3600
    )
    conversation, token = await service.start(context.channel, data.locale)
    return ConversationStarted(conversation_id=conversation.id, token=token)


@router.get("/conversations/{conversation_id}/messages", response_model=MessagesOut)
async def list_messages(
    visitor: VisitorContext = Depends(get_visitor),
    service: ConversationService = Depends(get_conversation_service),
) -> MessagesOut:
    return MessagesOut(items=await service.history(visitor.conversation))


@router.post(
    "/conversations/{conversation_id}/messages",
    response_model=MessagesOut,
    status_code=status.HTTP_201_CREATED,
)
async def post_message(
    data: VisitorMessageIn,
    request: Request,
    visitor: VisitorContext = Depends(get_visitor),
    service: ConversationService = Depends(get_conversation_service),
) -> MessagesOut:
    limiter = get_rate_limiter()
    await limiter.check(
        "widget_message_conv", str(visitor.conversation.id), limit=20, window_seconds=60
    )
    await limiter.check("widget_message_ip", client_ip(request), limit=60, window_seconds=600)
    items = await service.visitor_message(
        visitor.conversation, visitor.widget.channel, visitor.widget.company, data.content
    )
    return MessagesOut(items=items)


@router.post("/conversations/{conversation_id}/handover", response_model=MessagesOut)
async def request_human(
    visitor: VisitorContext = Depends(get_visitor),
    service: ConversationService = Depends(get_conversation_service),
) -> MessagesOut:
    return MessagesOut(
        items=await service.request_human(visitor.conversation, visitor.widget.channel)
    )


@router.get("/conversations/{conversation_id}/events")
async def events(
    visitor: VisitorContext = Depends(get_visitor),
    session: TenantSession = Depends(get_session),
    bus: EventBus = Depends(get_event_bus),
    settings: Settings = Depends(get_settings),
) -> StreamingResponse:
    """Server-Sent Events. The stream ends after ``sse_max_seconds``; the widget reconnects."""
    topic = conversation_topic(visitor.conversation.id)
    # Long-lived stream: give the database connection back to the pool before streaming.
    await session.close()

    async def stream() -> AsyncIterator[str]:
        deadline = time.monotonic() + settings.sse_max_seconds
        async with bus.subscribe(topic) as subscription:
            yield "retry: 3000\n\n"
            while (remaining := deadline - time.monotonic()) > 0:
                event = await subscription.get(
                    wait_seconds=min(settings.sse_heartbeat_seconds, remaining)
                )
                if event is None:
                    yield ": ping\n\n"
                    continue
                data = json.dumps(event["message"], separators=(",", ":"))
                yield f"event: {event['type']}\ndata: {data}\n\n"

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )
