"""Platform admin (superadmin) authentication. Runs on the ``app_platform`` connection."""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.core.errors import Unauthorized
from app.core.security import (
    AccessClaims,
    TokenScope,
    create_access_token,
    hash_password,
    password_needs_rehash,
    verify_password,
)
from app.modules.audit import service as audit
from app.modules.auth import sessions
from app.modules.auth.models import PlatformAdmin, PlatformRefreshToken


@dataclass(frozen=True, slots=True)
class PlatformTokens:
    access_token: str
    refresh_token: str


class PlatformAuthService:
    def __init__(self, session: AsyncSession, settings: Settings) -> None:
        self.session = session
        self.settings = settings

    def _issue(self, admin: PlatformAdmin, family_id: uuid.UUID | None = None) -> PlatformTokens:
        refresh = sessions.issue_platform_refresh_token(
            self.session, admin_id=admin.id, family_id=family_id
        )
        access = create_access_token(
            self.settings,
            AccessClaims(
                subject=admin.id, scope=TokenScope.PLATFORM, company_id=None, role="superadmin"
            ),
        )
        return PlatformTokens(access_token=access, refresh_token=refresh.raw)

    async def login(self, email: str, password: str) -> tuple[PlatformAdmin, PlatformTokens]:
        admin = (
            await self.session.execute(select(PlatformAdmin).where(PlatformAdmin.email == email))
        ).scalar_one_or_none()
        if not verify_password(admin.password_hash if admin else None, password) or admin is None:
            raise Unauthorized("Invalid e-mail or password", code="invalid_credentials")
        if not admin.is_active:
            raise Unauthorized("Account disabled", code="account_disabled")
        if password_needs_rehash(admin.password_hash):
            admin.password_hash = hash_password(password)
        admin.last_login_at = datetime.now(UTC)
        tokens = self._issue(admin)
        audit.record_platform(self.session, admin_id=admin.id, action="platform.login")
        await self.session.commit()
        return admin, tokens

    async def refresh(self, raw: str | None) -> PlatformTokens:
        record = await sessions.consume_platform_refresh_token(self.session, raw)
        admin = await self.session.get(PlatformAdmin, record.admin_id)
        if admin is None or not admin.is_active:
            await sessions.revoke_family(self.session, PlatformRefreshToken, record.family_id)
            await self.session.commit()
            raise Unauthorized(code="refresh_invalid")
        tokens = self._issue(admin, record.family_id)
        await self.session.commit()
        return tokens

    async def logout(self, raw: str | None) -> None:
        await sessions.revoke_by_raw_token(self.session, PlatformRefreshToken, raw)
        await self.session.commit()
