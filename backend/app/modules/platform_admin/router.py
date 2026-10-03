import uuid

from fastapi import APIRouter, Depends, Query, Request, Response, status
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings, get_settings
from app.core.cookies import clear_session_cookies, cookie_names, set_session_cookies
from app.core.errors import Unauthorized
from app.core.rate_limit import get_rate_limiter, limit_by_ip
from app.db import get_platform_session
from app.mail.sender import EmailDispatcher, get_dispatcher
from app.modules.auth.deps import get_current_platform_admin
from app.modules.auth.models import PlatformAdmin
from app.modules.auth.schemas import LoginRequest, PlatformAdminOut
from app.modules.platform_admin.companies import CompanyAdminService
from app.modules.platform_admin.schemas import (
    CompanyDetail,
    CompanyList,
    CompanyUsage,
    PlatformOverview,
)
from app.modules.platform_admin.service import PlatformAuthService
from app.modules.tenancy.models import CompanyStatus

router = APIRouter(prefix="/platform", tags=["platform"])


def get_platform_auth_service(
    session: AsyncSession = Depends(get_platform_session),
    settings: Settings = Depends(get_settings),
) -> PlatformAuthService:
    return PlatformAuthService(session, settings)


@router.post(
    "/auth/login",
    response_model=PlatformAdminOut,
    dependencies=[Depends(limit_by_ip("platform_login", limit=10, window_seconds=900))],
)
async def login(
    data: LoginRequest,
    response: Response,
    service: PlatformAuthService = Depends(get_platform_auth_service),
    settings: Settings = Depends(get_settings),
) -> PlatformAdminOut:
    await get_rate_limiter().check(
        "platform_login_account", data.email.lower(), limit=5, window_seconds=900
    )
    admin, tokens = await service.login(data.email, data.password)
    set_session_cookies(
        response,
        settings,
        access_token=tokens.access_token,
        refresh_token=tokens.refresh_token,
        platform=True,
    )
    return PlatformAdminOut.model_validate(admin)


@router.post("/auth/refresh", status_code=status.HTTP_204_NO_CONTENT, response_model=None)
async def refresh(
    request: Request,
    response: Response,
    service: PlatformAuthService = Depends(get_platform_auth_service),
    settings: Settings = Depends(get_settings),
) -> Response | None:
    try:
        tokens = await service.refresh(request.cookies.get(cookie_names(settings).platform_refresh))
    except Unauthorized as exc:
        error = JSONResponse(
            {"error": {"code": exc.code, "message": exc.message}}, status_code=exc.status_code
        )
        clear_session_cookies(error, settings, platform=True)
        return error
    set_session_cookies(
        response,
        settings,
        access_token=tokens.access_token,
        refresh_token=tokens.refresh_token,
        platform=True,
    )
    return None


@router.post("/auth/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    request: Request,
    response: Response,
    service: PlatformAuthService = Depends(get_platform_auth_service),
    settings: Settings = Depends(get_settings),
) -> None:
    await service.logout(request.cookies.get(cookie_names(settings).platform_refresh))
    clear_session_cookies(response, settings, platform=True)


@router.get("/auth/me", response_model=PlatformAdminOut)
async def me(admin: PlatformAdmin = Depends(get_current_platform_admin)) -> PlatformAdminOut:
    return PlatformAdminOut.model_validate(admin)


# --- companies -----------------------------------------------------------------------------


def get_company_admin_service(
    session: AsyncSession = Depends(get_platform_session),
) -> CompanyAdminService:
    return CompanyAdminService(session)


@router.get("/overview", response_model=PlatformOverview)
async def overview(
    _: PlatformAdmin = Depends(get_current_platform_admin),
    service: CompanyAdminService = Depends(get_company_admin_service),
) -> PlatformOverview:
    return await service.overview()


@router.get("/companies", response_model=CompanyList)
async def list_companies(
    q: str | None = Query(default=None, max_length=100),
    status: CompanyStatus | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    _: PlatformAdmin = Depends(get_current_platform_admin),
    service: CompanyAdminService = Depends(get_company_admin_service),
) -> CompanyList:
    return await service.list(query=q, status=status, limit=limit, offset=offset)


@router.get("/companies/{company_id}", response_model=CompanyDetail)
async def company_detail(
    company_id: uuid.UUID,
    _: PlatformAdmin = Depends(get_current_platform_admin),
    service: CompanyAdminService = Depends(get_company_admin_service),
) -> CompanyDetail:
    return await service.detail(company_id)


@router.post("/companies/{company_id}/deactivate", response_model=CompanyUsage)
async def deactivate_company(
    company_id: uuid.UUID,
    admin: PlatformAdmin = Depends(get_current_platform_admin),
    service: CompanyAdminService = Depends(get_company_admin_service),
) -> CompanyUsage:
    return await service.set_active(admin, company_id, active=False)


@router.post("/companies/{company_id}/activate", response_model=CompanyUsage)
async def activate_company(
    company_id: uuid.UUID,
    admin: PlatformAdmin = Depends(get_current_platform_admin),
    service: CompanyAdminService = Depends(get_company_admin_service),
) -> CompanyUsage:
    return await service.set_active(admin, company_id, active=True)


@router.post("/companies/{company_id}/schedule-deletion", response_model=CompanyUsage)
async def schedule_company_deletion(
    company_id: uuid.UUID,
    admin: PlatformAdmin = Depends(get_current_platform_admin),
    service: CompanyAdminService = Depends(get_company_admin_service),
    settings: Settings = Depends(get_settings),
    dispatcher: EmailDispatcher = Depends(get_dispatcher),
) -> CompanyUsage:
    """Schedules the final deletion in 30 days; reactivating the company cancels it."""
    return await service.schedule_deletion(
        admin, company_id, settings=settings, dispatcher=dispatcher
    )
