"""Team management inside a company (company_admin only)."""

import uuid
from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.config import Settings
from app.core.errors import AppError, Conflict, NotFound
from app.db import TenantSession
from app.mail.rendering import EmailTemplate
from app.mail.sender import EmailDispatcher, OutgoingEmail
from app.modules.audit import service as audit
from app.modules.auth import sessions
from app.modules.auth.deps import CurrentUser
from app.modules.auth.models import TokenPurpose, User, UserRole
from app.modules.auth.service import AuthService
from app.modules.billing.service import BillingService
from app.modules.users.schemas import InviteUserRequest, UpdateUserRequest


class LastAdminError(AppError):
    code = "last_admin"
    message = "A company needs at least one active administrator"


class UserService:
    def __init__(
        self, session: TenantSession, settings: Settings, dispatcher: EmailDispatcher
    ) -> None:
        self.session = session
        self.settings = settings
        self.dispatcher = dispatcher

    async def list_users(self, current: CurrentUser) -> list[User]:
        # Explicit company filter in addition to RLS (defence in depth).
        result = await self.session.execute(
            select(User).where(User.company_id == current.company.id).order_by(User.created_at)
        )
        return list(result.scalars())

    async def _get(self, current: CurrentUser, user_id: uuid.UUID) -> User:
        user = (
            await self.session.execute(
                select(User).where(User.id == user_id, User.company_id == current.company.id)
            )
        ).scalar_one_or_none()
        if user is None:
            raise NotFound()
        return user

    async def invite(self, current: CurrentUser, data: InviteUserRequest) -> User:
        await BillingService(self.session, self.settings).check_user_limit(current.company.id)
        user = User(
            company_id=current.company.id,
            email=data.email,
            full_name=data.full_name,
            role=data.role,
        )
        self.session.add(user)
        try:
            await self.session.flush()
        except IntegrityError as exc:
            raise Conflict("E-mail address already in use", code="email_taken") from exc
        raw = await self._invitation_token(user)
        audit.record(
            self.session,
            company_id=current.company.id,
            actor_user_id=current.user.id,
            action="user.invited",
            entity_type="user",
            entity_id=user.id,
            meta={"role": data.role.value},
        )
        await self.session.commit()
        await self._send_invitation(current, user, raw)
        return user

    async def resend_invitation(self, current: CurrentUser, user_id: uuid.UUID) -> None:
        user = await self._get(current, user_id)
        if user.password_hash is not None:
            raise Conflict("User already activated", code="already_activated")
        raw = await self._invitation_token(user)
        await self.session.commit()
        await self._send_invitation(current, user, raw)

    async def update(
        self, current: CurrentUser, user_id: uuid.UUID, data: UpdateUserRequest
    ) -> User:
        user = await self._get(current, user_id)
        changes: dict[str, object] = {}
        demotes_admin = (
            user.role == UserRole.COMPANY_ADMIN
            and user.is_active
            and (
                (data.role is not None and data.role != UserRole.COMPANY_ADMIN)
                or data.is_active is False
            )
        )
        if demotes_admin and await self._active_admin_count(current) <= 1:
            raise LastAdminError()

        if data.full_name is not None:
            user.full_name = data.full_name
            changes["full_name"] = True
        if data.role is not None and data.role != user.role:
            changes["role"] = data.role.value
            user.role = data.role
        if data.is_active is not None and data.is_active != user.is_active:
            changes["is_active"] = data.is_active
            user.is_active = data.is_active
            if not data.is_active:
                await sessions.revoke_all_for_user(self.session, user.id)

        if changes:
            audit.record(
                self.session,
                company_id=current.company.id,
                actor_user_id=current.user.id,
                action="user.updated",
                entity_type="user",
                entity_id=user.id,
                meta=changes,
            )
        await self.session.commit()
        return user

    async def _active_admin_count(self, current: CurrentUser) -> int:
        count = await self.session.scalar(
            select(func.count())
            .select_from(User)
            .where(
                User.company_id == current.company.id,
                User.role == UserRole.COMPANY_ADMIN,
                User.is_active.is_(True),
            )
        )
        return int(count or 0)

    async def _invitation_token(self, user: User) -> str:
        auth = AuthService(self.session, self.settings, self.dispatcher)
        return await auth.create_user_token(
            user, TokenPurpose.INVITATION, timedelta(hours=self.settings.invitation_ttl_hours)
        )

    async def _send_invitation(self, current: CurrentUser, user: User, raw: str) -> None:
        await self.dispatcher.dispatch(
            OutgoingEmail(
                to=user.email,
                template=EmailTemplate.INVITATION,
                locale=current.company.default_locale.value,
                context={
                    "name": user.full_name,
                    "company_name": current.company.name,
                    "link": (
                        f"{self.settings.frontend_url.rstrip('/')}/accept-invitation?token={raw}"
                    ),
                    "valid_hours": self.settings.invitation_ttl_hours,
                },
            )
        )
