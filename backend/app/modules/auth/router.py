from fastapi import APIRouter, Depends, Request, Response, status
from fastapi.responses import JSONResponse

from app.config import Settings, get_settings
from app.core.cookies import (
    clear_session_cookies,
    cookie_names,
    set_csrf_cookie,
    set_session_cookies,
)
from app.core.errors import Unauthorized
from app.core.rate_limit import client_ip, get_rate_limiter, limit_by_ip
from app.core.security import generate_token
from app.modules.auth.deps import CurrentUser, get_auth_service, get_current_user
from app.modules.auth.models import User
from app.modules.auth.schemas import (
    AcceptedResponse,
    AcceptInvitationRequest,
    ChangePasswordRequest,
    CompanyOut,
    CsrfResponse,
    EmailRequest,
    LoginRequest,
    MeResponse,
    RegisterRequest,
    ResetPasswordRequest,
    TokenRequest,
)
from app.modules.auth.service import AuthService
from app.modules.tenancy.models import Company

router = APIRouter(prefix="/auth", tags=["auth"])


# Limits per client IP; login is additionally limited per e-mail address.
async def _register_limit(request: Request, settings: Settings = Depends(get_settings)) -> None:
    await get_rate_limiter().check(
        "register",
        client_ip(request),
        limit=settings.register_rate_limit_per_hour,
        window_seconds=3600,
    )


_login_limit = Depends(limit_by_ip("login", limit=20, window_seconds=300))
_email_limit = Depends(limit_by_ip("email_actions", limit=5, window_seconds=900))
_token_limit = Depends(limit_by_ip("token_actions", limit=20, window_seconds=900))
_refresh_limit = Depends(limit_by_ip("refresh", limit=60, window_seconds=300))


def me_response(user: User, company: Company) -> MeResponse:
    return MeResponse(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        role=user.role,
        is_active=user.is_active,
        is_email_verified=user.is_email_verified,
        company=CompanyOut.model_validate(company),
    )


@router.get("/csrf", response_model=CsrfResponse)
async def csrf(
    request: Request, response: Response, settings: Settings = Depends(get_settings)
) -> CsrfResponse:
    token = request.cookies.get(cookie_names(settings).csrf) or generate_token()
    set_csrf_cookie(response, settings, token)
    return CsrfResponse(csrf_token=token)


@router.post(
    "/register",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=AcceptedResponse,
    dependencies=[Depends(_register_limit)],
)
async def register(
    data: RegisterRequest, service: AuthService = Depends(get_auth_service)
) -> AcceptedResponse:
    await service.register(data)
    return AcceptedResponse()


@router.post("/verify-email", status_code=status.HTTP_204_NO_CONTENT, dependencies=[_token_limit])
async def verify_email(
    data: TokenRequest, service: AuthService = Depends(get_auth_service)
) -> None:
    await service.verify_email(data.token)


@router.post(
    "/verify-email/resend",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=AcceptedResponse,
    dependencies=[_email_limit],
)
async def resend_verification(
    data: EmailRequest, service: AuthService = Depends(get_auth_service)
) -> AcceptedResponse:
    await service.resend_verification(data.email)
    return AcceptedResponse()


@router.post("/login", response_model=MeResponse, dependencies=[_login_limit])
async def login(
    data: LoginRequest,
    response: Response,
    service: AuthService = Depends(get_auth_service),
    settings: Settings = Depends(get_settings),
) -> MeResponse:
    await get_rate_limiter().check(
        "login_account", data.email.lower(), limit=10, window_seconds=900
    )
    user, company, tokens = await service.login(data.email, data.password)
    set_session_cookies(
        response, settings, access_token=tokens.access_token, refresh_token=tokens.refresh_token
    )
    return me_response(user, company)


@router.post(
    "/refresh",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[_refresh_limit],
    response_model=None,
)
async def refresh(
    request: Request,
    response: Response,
    service: AuthService = Depends(get_auth_service),
    settings: Settings = Depends(get_settings),
) -> Response | None:
    try:
        tokens = await service.refresh(request.cookies.get(cookie_names(settings).refresh))
    except Unauthorized as exc:
        # Build the error response here so the stale cookies are cleared with it.
        error = JSONResponse(
            {"error": {"code": exc.code, "message": exc.message}}, status_code=exc.status_code
        )
        clear_session_cookies(error, settings)
        return error
    set_session_cookies(
        response, settings, access_token=tokens.access_token, refresh_token=tokens.refresh_token
    )
    return None


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    request: Request,
    response: Response,
    service: AuthService = Depends(get_auth_service),
    settings: Settings = Depends(get_settings),
) -> None:
    await service.logout(request.cookies.get(cookie_names(settings).refresh))
    clear_session_cookies(response, settings)


@router.post(
    "/password/forgot",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=AcceptedResponse,
    dependencies=[_email_limit],
)
async def forgot_password(
    data: EmailRequest, service: AuthService = Depends(get_auth_service)
) -> AcceptedResponse:
    await service.forgot_password(data.email)
    return AcceptedResponse()


@router.post("/password/reset", status_code=status.HTTP_204_NO_CONTENT, dependencies=[_token_limit])
async def reset_password(
    data: ResetPasswordRequest, service: AuthService = Depends(get_auth_service)
) -> None:
    await service.reset_password(data.token, data.password)


@router.post(
    "/invitation/accept", status_code=status.HTTP_204_NO_CONTENT, dependencies=[_token_limit]
)
async def accept_invitation(
    data: AcceptInvitationRequest, service: AuthService = Depends(get_auth_service)
) -> None:
    await service.accept_invitation(data.token, data.password, data.full_name)


@router.get("/me", response_model=MeResponse)
async def me(current: CurrentUser = Depends(get_current_user)) -> MeResponse:
    return me_response(current.user, current.company)


@router.post("/me/password", status_code=status.HTTP_204_NO_CONTENT)
async def change_password(
    data: ChangePasswordRequest,
    response: Response,
    current: CurrentUser = Depends(get_current_user),
    service: AuthService = Depends(get_auth_service),
    settings: Settings = Depends(get_settings),
) -> None:
    await get_rate_limiter().check(
        "change_password", str(current.user.id), limit=5, window_seconds=900
    )
    tokens = await service.change_password(current.user, data.current_password, data.new_password)
    set_session_cookies(
        response, settings, access_token=tokens.access_token, refresh_token=tokens.refresh_token
    )
