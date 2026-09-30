"""FastAPI dependencies for authenticated tenant users and platform admins."""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings, get_settings
from app.core.cookies import cookie_names
from app.core.errors import Forbidden, Unauthorized
from app.core.security import InvalidTokenError, TokenScope, decode_access_token
from app.db import TenantSession, get_platform_session, get_session
from app.mail.sender import EmailDispatcher, get_dispatcher
from app.modules.auth.models import PlatformAdmin, User, UserRole
from app.modules.auth.service import AuthService
from app.modules.tenancy.models import Company, CompanyStatus


@dataclass(frozen=True, slots=True)
class CurrentUser:
    user: User
    company: Company


def get_auth_service(
    session: TenantSession = Depends(get_session),
    settings: Settings = Depends(get_settings),
    dispatcher: EmailDispatcher = Depends(get_dispatcher),
) -> AuthService:
    return AuthService(session, settings, dispatcher)


async def get_current_user(
    request: Request,
    session: TenantSession = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> CurrentUser:
    token = request.cookies.get(cookie_names(settings).access)
    if not token:
        raise Unauthorized()
    try:
        claims = decode_access_token(settings, token)
    except InvalidTokenError as exc:
        raise Unauthorized(code="token_invalid") from exc
    if claims.scope != TokenScope.TENANT or claims.company_id is None:
        raise Unauthorized(code="token_invalid")

    # From here on every query in this request runs inside the user's tenant.
    await session.set_tenant(claims.company_id)
    user = await session.get(User, claims.subject)
    if user is None or not user.is_active or user.company_id != claims.company_id:
        raise Unauthorized(code="token_invalid")
    company = await session.get(Company, user.company_id)
    if company is None or company.status != CompanyStatus.ACTIVE:
        raise Unauthorized(code="company_deactivated")
    return CurrentUser(user=user, company=company)


def require_roles(*roles: UserRole) -> Callable[..., Awaitable[CurrentUser]]:
    async def dependency(current: CurrentUser = Depends(get_current_user)) -> CurrentUser:
        if current.user.role not in roles:
            raise Forbidden()
        return current

    return dependency


require_company_admin = require_roles(UserRole.COMPANY_ADMIN)
require_staff = require_roles(UserRole.COMPANY_ADMIN, UserRole.OPERATOR)


async def get_current_platform_admin(
    request: Request,
    session: AsyncSession = Depends(get_platform_session),
    settings: Settings = Depends(get_settings),
) -> PlatformAdmin:
    token = request.cookies.get(cookie_names(settings).platform_access)
    if not token:
        raise Unauthorized()
    try:
        claims = decode_access_token(settings, token)
    except InvalidTokenError as exc:
        raise Unauthorized(code="token_invalid") from exc
    if claims.scope != TokenScope.PLATFORM:
        raise Unauthorized(code="token_invalid")
    admin = await session.get(PlatformAdmin, claims.subject)
    if admin is None or not admin.is_active:
        raise Unauthorized(code="token_invalid")
    return admin
