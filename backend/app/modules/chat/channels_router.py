"""Company admins configure their website widget here."""

import secrets

from fastapi import APIRouter, Depends
from sqlalchemy import select

from app.db import TenantSession, get_session
from app.modules.audit import service as audit
from app.modules.auth.deps import CurrentUser, require_company_admin
from app.modules.chat.models import Channel, ChannelType
from app.modules.chat.schemas import WidgetChannelOut, WidgetChannelUpdate, WidgetSettings

router = APIRouter(prefix="/channels", tags=["channels"])


def new_public_key() -> str:
    return "wk_" + secrets.token_urlsafe(24)


async def get_or_create_widget(session: TenantSession, current: CurrentUser) -> Channel:
    channel = (
        await session.execute(
            select(Channel).where(
                Channel.company_id == current.company.id,
                Channel.channel_type == ChannelType.WEB_WIDGET,
            )
        )
    ).scalar_one_or_none()
    if channel is None:
        channel = Channel(
            company_id=current.company.id,
            channel_type=ChannelType.WEB_WIDGET,
            public_key=new_public_key(),
            is_enabled=False,  # disabled until the admin adds the company's website
            allowed_origins=[],
            settings=WidgetSettings().model_dump(),
        )
        session.add(channel)
        await session.commit()
    return channel


def channel_out(channel: Channel) -> WidgetChannelOut:
    return WidgetChannelOut(
        public_key=channel.public_key,
        is_enabled=channel.is_enabled,
        allowed_origins=list(channel.allowed_origins),
        settings=WidgetSettings.model_validate(channel.settings or {}),
    )


@router.get("/widget", response_model=WidgetChannelOut)
async def get_widget(
    current: CurrentUser = Depends(require_company_admin),
    session: TenantSession = Depends(get_session),
) -> WidgetChannelOut:
    return channel_out(await get_or_create_widget(session, current))


@router.patch("/widget", response_model=WidgetChannelOut)
async def update_widget(
    data: WidgetChannelUpdate,
    current: CurrentUser = Depends(require_company_admin),
    session: TenantSession = Depends(get_session),
) -> WidgetChannelOut:
    channel = await get_or_create_widget(session, current)
    changes: dict[str, object] = {}
    if data.is_enabled is not None:
        channel.is_enabled = data.is_enabled
        changes["is_enabled"] = data.is_enabled
    if data.allowed_origins is not None:
        channel.allowed_origins = data.allowed_origins
        changes["allowed_origins"] = len(data.allowed_origins)
    if data.settings is not None:
        channel.settings = data.settings.model_dump()
        changes["settings"] = True
    if changes:
        audit.record(
            session,
            company_id=current.company.id,
            actor_user_id=current.user.id,
            action="widget.updated",
            entity_type="channel",
            entity_id=channel.id,
            meta=changes,
        )
        await session.commit()
    return channel_out(channel)


@router.post("/widget/rotate-key", response_model=WidgetChannelOut)
async def rotate_widget_key(
    current: CurrentUser = Depends(require_company_admin),
    session: TenantSession = Depends(get_session),
) -> WidgetChannelOut:
    """Invalidates the embed code (e.g. after misuse); the website snippet must be updated."""
    channel = await get_or_create_widget(session, current)
    channel.public_key = new_public_key()
    audit.record(
        session,
        company_id=current.company.id,
        actor_user_id=current.user.id,
        action="widget.key_rotated",
        entity_type="channel",
        entity_id=channel.id,
    )
    await session.commit()
    return channel_out(channel)
