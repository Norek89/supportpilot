"""Tenant authentication use cases: registration, login, e-mail verification, password reset."""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from slugify import slugify
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError

from app.config import Settings
from app.core.errors import AppError, Unauthorized
from app.core.logging import get_logger
from app.core.security import (
    AccessClaims,
    TokenScope,
    create_access_token,
    generate_token,
    hash_password,
    hash_token,
    password_needs_rehash,
    verify_password,
)
from app.db import TenantSession
from app.mail.rendering import EmailTemplate
from app.mail.sender import EmailDispatcher, OutgoingEmail
from app.modules.audit import service as audit
from app.modules.auth import sessions
from app.modules.auth.models import RefreshToken, TokenPurpose, User, UserRole, UserToken
from app.modules.auth.schemas import RegisterRequest
from app.modules.billing.service import new_trial
from app.modules.tenancy.models import Company, CompanyStatus

log = get_logger(__name__)


class InvalidToken(AppError):
    code = "invalid_token"
    message = "The link is invalid or has expired"


@dataclass(frozen=True, slots=True)
class SessionTokens:
    access_token: str
    refresh_token: str


def _now() -> datetime:
    return datetime.now(UTC)


class AuthService:
    def __init__(
        self, session: TenantSession, settings: Settings, dispatcher: EmailDispatcher
    ) -> None:
        self.session = session
        self.settings = settings
        self.dispatcher = dispatcher

    # --- lookups -------------------------------------------------------------------------

    async def _find_user_by_email(self, email: str) -> User | None:
        """Resolve the tenant via the narrow lookup function, then read the user under RLS."""
        company_id = await self.session.scalar(select(func.auth_company_for_email(email)))
        if company_id is None:
            return None
        await self.session.set_tenant(company_id)
        result = await self.session.execute(select(User).where(User.email == email))
        return result.scalar_one_or_none()

    async def get_company(self, company_id: uuid.UUID) -> Company:
        company = await self.session.get(Company, company_id)
        if company is None:  # pragma: no cover - FK guarantees existence
            raise Unauthorized()
        return company

    async def _unique_slug(self, name: str) -> str:
        base = slugify(name, max_length=60, word_boundary=True) or "firma"
        slug = base
        for _ in range(5):
            # Slugs are global, but other tenants' rows are invisible under RLS.
            if not await self.session.scalar(select(func.company_slug_exists(slug))):
                return slug
            slug = f"{base}-{generate_token()[:6].lower()}"
        return f"{base}-{uuid.uuid4().hex[:12]}"

    # --- one-time tokens -----------------------------------------------------------------

    async def create_user_token(self, user: User, purpose: TokenPurpose, ttl: timedelta) -> str:
        # Only one valid token per purpose: invalidate older ones.
        await self.session.execute(
            update(UserToken)
            .where(
                UserToken.user_id == user.id,
                UserToken.purpose == purpose,
                UserToken.used_at.is_(None),
            )
            .values(used_at=_now())
        )
        raw = generate_token()
        self.session.add(
            UserToken(
                company_id=user.company_id,
                user_id=user.id,
                purpose=purpose,
                token_hash=hash_token(raw),
                expires_at=_now() + ttl,
            )
        )
        return raw

    async def _consume_user_token(self, raw: str, purpose: TokenPurpose) -> User:
        token_hash = hash_token(raw)
        company_id = await self.session.scalar(select(func.auth_company_for_user_token(token_hash)))
        if company_id is None:
            raise InvalidToken()
        await self.session.set_tenant(company_id)
        token = (
            await self.session.execute(
                select(UserToken)
                .where(UserToken.token_hash == token_hash, UserToken.purpose == purpose)
                .with_for_update()
            )
        ).scalar_one_or_none()
        if token is None or token.used_at is not None or token.expires_at <= _now():
            raise InvalidToken()
        token.used_at = _now()
        user = await self.session.get(User, token.user_id)
        if user is None or not user.is_active:
            raise InvalidToken()
        return user

    def _link(self, path: str, token: str) -> str:
        return f"{self.settings.frontend_url.rstrip('/')}{path}?token={token}"

    # --- use cases -----------------------------------------------------------------------

    async def register(self, data: RegisterRequest) -> None:
        """Create company + first admin. Responds identically whether or not the e-mail exists."""
        password_hash = hash_password(data.password)  # always hash: keeps timing uniform
        existing = await self._find_user_by_email(data.email)
        if existing is not None:
            await self._notify_account_exists(data.email, data.locale.value)
            return

        company_id = uuid.uuid4()
        await self.session.set_tenant(company_id)
        company = Company(
            id=company_id,
            name=data.company_name,
            slug=await self._unique_slug(data.company_name),
            default_locale=data.locale,
        )
        user = User(
            company_id=company_id,
            email=data.email,
            password_hash=password_hash,
            full_name=data.full_name,
            role=UserRole.COMPANY_ADMIN,
        )
        self.session.add(company)
        await self.session.flush()
        self.session.add(new_trial(company_id, self.settings))
        self.session.add(user)
        try:
            await self.session.flush()
        except IntegrityError:
            # Concurrent registration with the same address.
            await self.session.rollback()
            await self._notify_account_exists(data.email, data.locale.value)
            return

        raw = await self.create_user_token(
            user,
            TokenPurpose.EMAIL_VERIFICATION,
            timedelta(hours=self.settings.email_verification_ttl_hours),
        )
        audit.record(
            self.session,
            company_id=company_id,
            actor_user_id=user.id,
            action="company.registered",
            entity_type="company",
            entity_id=company_id,
        )
        await self.session.commit()
        log.info("company_registered", company_id=str(company_id), user_id=str(user.id))

        await self.dispatcher.dispatch(
            OutgoingEmail(
                to=user.email,
                template=EmailTemplate.VERIFY_EMAIL,
                locale=company.default_locale.value,
                context={
                    "name": user.full_name,
                    "company_name": company.name,
                    "link": self._link("/verify-email", raw),
                    "valid_hours": self.settings.email_verification_ttl_hours,
                },
            )
        )

    async def _notify_account_exists(self, email: str, locale: str) -> None:
        await self.dispatcher.dispatch(
            OutgoingEmail(
                to=email,
                template=EmailTemplate.ACCOUNT_EXISTS,
                locale=locale,
                context={"link": f"{self.settings.frontend_url.rstrip('/')}/forgot-password"},
            )
        )

    async def resend_verification(self, email: str) -> None:
        user = await self._find_user_by_email(email)
        if user is None or user.is_email_verified or not user.is_active:
            return
        await self.session.set_tenant(user.company_id)
        company = await self.get_company(user.company_id)
        raw = await self.create_user_token(
            user,
            TokenPurpose.EMAIL_VERIFICATION,
            timedelta(hours=self.settings.email_verification_ttl_hours),
        )
        await self.session.commit()
        await self.dispatcher.dispatch(
            OutgoingEmail(
                to=user.email,
                template=EmailTemplate.VERIFY_EMAIL,
                locale=company.default_locale.value,
                context={
                    "name": user.full_name,
                    "company_name": company.name,
                    "link": self._link("/verify-email", raw),
                    "valid_hours": self.settings.email_verification_ttl_hours,
                },
            )
        )

    async def verify_email(self, raw: str) -> None:
        user = await self._consume_user_token(raw, TokenPurpose.EMAIL_VERIFICATION)
        user.email_verified_at = user.email_verified_at or _now()
        audit.record(
            self.session,
            company_id=user.company_id,
            actor_user_id=user.id,
            action="user.email_verified",
            entity_type="user",
            entity_id=user.id,
        )
        await self.session.commit()

    async def login(self, email: str, password: str) -> tuple[User, Company, SessionTokens]:
        user = await self._find_user_by_email(email)
        # verify_password runs a full argon2 check even when the user does not exist.
        if not verify_password(user.password_hash if user else None, password) or user is None:
            raise Unauthorized("Invalid e-mail or password", code="invalid_credentials")
        if not user.is_active:
            raise Unauthorized("Account disabled", code="account_disabled")

        await self.session.set_tenant(user.company_id)
        company = await self.get_company(user.company_id)
        if company.status != CompanyStatus.ACTIVE:
            raise Unauthorized("Company deactivated", code="company_deactivated")
        if not user.is_email_verified:
            raise Unauthorized("E-mail not verified", code="email_not_verified")

        if user.password_hash and password_needs_rehash(user.password_hash):
            user.password_hash = hash_password(password)
        user.last_login_at = _now()
        tokens = self._issue_session(user)
        audit.record(
            self.session,
            company_id=user.company_id,
            actor_user_id=user.id,
            action="user.login",
            entity_type="user",
            entity_id=user.id,
        )
        await self.session.commit()
        return user, company, tokens

    def _issue_session(self, user: User, family_id: uuid.UUID | None = None) -> SessionTokens:
        refresh = sessions.issue_user_refresh_token(
            self.session,
            self.settings,
            user_id=user.id,
            company_id=user.company_id,
            family_id=family_id,
        )
        access = create_access_token(
            self.settings,
            AccessClaims(
                subject=user.id,
                scope=TokenScope.TENANT,
                company_id=user.company_id,
                role=user.role.value,
            ),
        )
        return SessionTokens(access_token=access, refresh_token=refresh.raw)

    async def refresh(self, raw: str | None) -> SessionTokens:
        record = await sessions.consume_user_refresh_token(self.session, raw)
        user = await self.session.get(User, record.user_id)
        company = await self.get_company(record.company_id)
        if (
            user is None
            or not user.is_active
            or not user.is_email_verified
            or company.status != CompanyStatus.ACTIVE
        ):
            await sessions.revoke_family(self.session, RefreshToken, record.family_id)
            await self.session.commit()
            raise Unauthorized(code="refresh_invalid")
        tokens = self._issue_session(user, family_id=record.family_id)
        await self.session.commit()
        return tokens

    async def logout(self, raw: str | None) -> None:
        await sessions.revoke_user_session(self.session, raw)
        await self.session.commit()

    async def forgot_password(self, email: str) -> None:
        user = await self._find_user_by_email(email)
        if user is None or not user.is_active:
            return
        await self.session.set_tenant(user.company_id)
        company = await self.get_company(user.company_id)
        raw = await self.create_user_token(
            user,
            TokenPurpose.PASSWORD_RESET,
            timedelta(minutes=self.settings.password_reset_ttl_minutes),
        )
        await self.session.commit()
        await self.dispatcher.dispatch(
            OutgoingEmail(
                to=user.email,
                template=EmailTemplate.PASSWORD_RESET,
                locale=company.default_locale.value,
                context={
                    "name": user.full_name,
                    "link": self._link("/reset-password", raw),
                    "valid_minutes": self.settings.password_reset_ttl_minutes,
                },
            )
        )

    async def reset_password(self, raw: str, password: str) -> None:
        user = await self._consume_user_token(raw, TokenPurpose.PASSWORD_RESET)
        user.password_hash = hash_password(password)
        # Receiving the e-mail proves ownership of the address.
        user.email_verified_at = user.email_verified_at or _now()
        await sessions.revoke_all_for_user(self.session, user.id)
        audit.record(
            self.session,
            company_id=user.company_id,
            actor_user_id=user.id,
            action="user.password_reset",
            entity_type="user",
            entity_id=user.id,
        )
        await self.session.commit()

    async def accept_invitation(self, raw: str, password: str, full_name: str | None) -> None:
        user = await self._consume_user_token(raw, TokenPurpose.INVITATION)
        user.password_hash = hash_password(password)
        user.email_verified_at = user.email_verified_at or _now()
        if full_name:
            user.full_name = full_name
        audit.record(
            self.session,
            company_id=user.company_id,
            actor_user_id=user.id,
            action="user.invitation_accepted",
            entity_type="user",
            entity_id=user.id,
        )
        await self.session.commit()

    async def change_password(self, user: User, current: str, new: str) -> SessionTokens:
        if not verify_password(user.password_hash, current):
            raise AppError("Current password is wrong", code="invalid_current_password")
        user.password_hash = hash_password(new)
        # Log out every other session, then start a fresh one for this device.
        await sessions.revoke_all_for_user(self.session, user.id)
        tokens = self._issue_session(user)
        audit.record(
            self.session,
            company_id=user.company_id,
            actor_user_id=user.id,
            action="user.password_changed",
            entity_type="user",
            entity_id=user.id,
        )
        await self.session.commit()
        return tokens
