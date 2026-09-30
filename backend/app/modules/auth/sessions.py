"""Rotating refresh-token sessions, shared by tenant users and platform admins."""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.core.errors import Unauthorized
from app.core.logging import get_logger
from app.core.security import generate_token, hash_token
from app.db import TenantSession
from app.modules.auth.models import PlatformRefreshToken, RefreshToken

log = get_logger(__name__)

# Two tabs refreshing at the same moment would otherwise look like token theft.
ROTATION_GRACE = timedelta(seconds=20)
# Platform sessions are deliberately shorter than tenant sessions.
PLATFORM_REFRESH_TTL = timedelta(days=1)


@dataclass(frozen=True, slots=True)
class IssuedRefreshToken:
    raw: str
    family_id: uuid.UUID


def _now() -> datetime:
    return datetime.now(UTC)


def issue_user_refresh_token(
    session: AsyncSession,
    settings: Settings,
    *,
    user_id: uuid.UUID,
    company_id: uuid.UUID,
    family_id: uuid.UUID | None = None,
) -> IssuedRefreshToken:
    raw, family = generate_token(), family_id or uuid.uuid4()
    session.add(
        RefreshToken(
            user_id=user_id,
            company_id=company_id,
            family_id=family,
            token_hash=hash_token(raw),
            expires_at=_now() + timedelta(days=settings.refresh_token_ttl_days),
        )
    )
    return IssuedRefreshToken(raw=raw, family_id=family)


def issue_platform_refresh_token(
    session: AsyncSession, *, admin_id: uuid.UUID, family_id: uuid.UUID | None = None
) -> IssuedRefreshToken:
    raw, family = generate_token(), family_id or uuid.uuid4()
    session.add(
        PlatformRefreshToken(
            admin_id=admin_id,
            family_id=family,
            token_hash=hash_token(raw),
            expires_at=_now() + PLATFORM_REFRESH_TTL,
        )
    )
    return IssuedRefreshToken(raw=raw, family_id=family)


async def _consume[T: (RefreshToken, PlatformRefreshToken)](
    session: AsyncSession, model: type[T], raw: str | None
) -> T:
    """Validate and mark a refresh token as rotated.

    Reuse of an already rotated token (outside the grace window) revokes the whole family.
    """
    if not raw:
        raise Unauthorized(code="refresh_missing")
    record = (
        await session.execute(
            select(model).where(model.token_hash == hash_token(raw)).with_for_update()
        )
    ).scalar_one_or_none()
    now = _now()
    if record is None or record.revoked_at is not None or record.expires_at <= now:
        raise Unauthorized(code="refresh_invalid")
    if record.rotated_at is not None and now - record.rotated_at > ROTATION_GRACE:
        await revoke_family(session, model, record.family_id)
        await session.commit()
        log.warning(
            "refresh_token_reuse_detected",
            family_id=str(record.family_id),
            table=model.__tablename__,
        )
        raise Unauthorized(code="refresh_reused")
    record.rotated_at = record.rotated_at or now
    return record


async def _enter_refresh_token_tenant(session: TenantSession, raw: str | None) -> None:
    """Refresh tokens arrive before the tenant is known: resolve it via the lookup function."""
    if not raw:
        return
    company_id = await session.scalar(select(func.auth_company_for_refresh_token(hash_token(raw))))
    if company_id is not None:
        await session.set_tenant(company_id)


async def consume_user_refresh_token(session: TenantSession, raw: str | None) -> RefreshToken:
    await _enter_refresh_token_tenant(session, raw)
    return await _consume(session, RefreshToken, raw)


async def consume_platform_refresh_token(
    session: AsyncSession, raw: str | None
) -> PlatformRefreshToken:
    return await _consume(session, PlatformRefreshToken, raw)


async def revoke_family(
    session: AsyncSession,
    model: type[RefreshToken] | type[PlatformRefreshToken],
    family_id: uuid.UUID,
) -> None:
    await session.execute(
        update(model)
        .where(model.family_id == family_id, model.revoked_at.is_(None))
        .values(revoked_at=_now())
    )


async def revoke_user_session(session: TenantSession, raw: str | None) -> None:
    await _enter_refresh_token_tenant(session, raw)
    await revoke_by_raw_token(session, RefreshToken, raw)


async def revoke_by_raw_token(
    session: AsyncSession,
    model: type[RefreshToken] | type[PlatformRefreshToken],
    raw: str | None,
) -> None:
    if not raw:
        return
    family_id = await session.scalar(
        select(model.family_id).where(model.token_hash == hash_token(raw))
    )
    if family_id is not None:
        await revoke_family(session, model, family_id)


async def revoke_all_for_user(session: AsyncSession, user_id: uuid.UUID) -> None:
    await session.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=_now())
    )
