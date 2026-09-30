from fastapi import APIRouter, Depends, Request, Response, status
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings, get_settings
from app.core.cookies import clear_session_cookies, cookie_names, set_session_cookies
from app.core.errors import Unauthorized
from app.core.rate_limit import get_rate_limiter, limit_by_ip
from app.db import get_platform_session
from app.modules.auth.deps import get_current_platform_admin
from app.modules.auth.models import PlatformAdmin
from app.modules.auth.schemas import LoginRequest, PlatformAdminOut
from app.modules.platform_admin.service import PlatformAuthService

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
