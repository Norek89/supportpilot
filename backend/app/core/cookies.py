"""Auth cookie handling.

- access token: httpOnly, sent to all ``/api`` routes
- refresh token: httpOnly, only sent to the auth routes (refresh/logout)
- CSRF token: readable by JS (double-submit pattern)

With HTTPS the ``__Host-``/``__Secure-`` prefixes stop subdomains from planting cookies.
"""

from dataclasses import dataclass

from starlette.responses import Response

from app.config import Settings

REFRESH_COOKIE_PATH = "/api/v1/auth"
PLATFORM_REFRESH_COOKIE_PATH = "/api/v1/platform/auth"


@dataclass(frozen=True, slots=True)
class CookieNames:
    access: str
    refresh: str
    csrf: str
    platform_access: str
    platform_refresh: str


def cookie_names(settings: Settings) -> CookieNames:
    if settings.cookie_secure:
        return CookieNames(
            access="__Host-sp_access",
            refresh="__Secure-sp_refresh",
            csrf="__Host-sp_csrf",
            platform_access="__Host-sp_platform_access",
            platform_refresh="__Secure-sp_platform_refresh",
        )
    return CookieNames(
        access="sp_access",
        refresh="sp_refresh",
        csrf="sp_csrf",
        platform_access="sp_platform_access",
        platform_refresh="sp_platform_refresh",
    )


def set_session_cookies(
    response: Response,
    settings: Settings,
    *,
    access_token: str,
    refresh_token: str,
    platform: bool = False,
) -> None:
    names = cookie_names(settings)
    response.set_cookie(
        names.platform_access if platform else names.access,
        access_token,
        max_age=settings.access_token_ttl_seconds,
        path="/",
        secure=settings.cookie_secure,
        httponly=True,
        samesite="lax",
    )
    response.set_cookie(
        names.platform_refresh if platform else names.refresh,
        refresh_token,
        max_age=settings.refresh_token_ttl_days * 86400,
        path=PLATFORM_REFRESH_COOKIE_PATH if platform else REFRESH_COOKIE_PATH,
        secure=settings.cookie_secure,
        httponly=True,
        samesite="strict",
    )


def clear_session_cookies(
    response: Response, settings: Settings, *, platform: bool = False
) -> None:
    names = cookie_names(settings)
    response.delete_cookie(
        names.platform_access if platform else names.access,
        path="/",
        secure=settings.cookie_secure,
        httponly=True,
        samesite="lax",
    )
    response.delete_cookie(
        names.platform_refresh if platform else names.refresh,
        path=PLATFORM_REFRESH_COOKIE_PATH if platform else REFRESH_COOKIE_PATH,
        secure=settings.cookie_secure,
        httponly=True,
        samesite="strict",
    )


def set_csrf_cookie(response: Response, settings: Settings, token: str) -> None:
    response.set_cookie(
        cookie_names(settings).csrf,
        token,
        max_age=86400 * 7,
        path="/",
        secure=settings.cookie_secure,
        httponly=False,
        samesite="lax",
    )
