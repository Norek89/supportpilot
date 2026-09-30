"""Pure ASGI middlewares: request id, security headers and CSRF protection."""

import secrets
import uuid
from http.cookies import SimpleCookie

import structlog
from starlette.datastructures import MutableHeaders
from starlette.responses import JSONResponse, Response
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.cookies import CookieNames

REQUEST_ID_HEADER = "x-request-id"
CSRF_HEADER = "x-csrf-token"
_SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS", "TRACE"})


class RequestIdMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        incoming = dict(scope["headers"]).get(REQUEST_ID_HEADER.encode(), b"").decode()
        # Accept only well-formed ids from upstream proxies to avoid log injection.
        request_id = incoming if _is_uuid(incoming) else str(uuid.uuid4())
        structlog.contextvars.clear_contextvars()
        structlog.contextvars.bind_contextvars(request_id=request_id)

        async def send_wrapper(message: Message) -> None:
            if message["type"] == "http.response.start":
                MutableHeaders(scope=message).append(REQUEST_ID_HEADER, request_id)
            await send(message)

        await self.app(scope, receive, send_wrapper)


class SecurityHeadersMiddleware:
    """API responses are JSON only, so a very strict policy is safe."""

    HEADERS = (
        ("x-content-type-options", "nosniff"),
        ("x-frame-options", "DENY"),
        ("referrer-policy", "no-referrer"),
        ("content-security-policy", "default-src 'none'; frame-ancestors 'none'"),
        ("cross-origin-opener-policy", "same-origin"),
        ("permissions-policy", "camera=(), microphone=(), geolocation=()"),
        ("cache-control", "no-store"),
    )

    def __init__(self, app: ASGIApp, *, hsts: bool) -> None:
        self.app = app
        self.hsts = hsts

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def send_wrapper(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                for name, value in self.HEADERS:
                    headers.setdefault(name, value)
                if self.hsts:
                    headers.setdefault(
                        "strict-transport-security", "max-age=63072000; includeSubDomains"
                    )
            await send(message)

        await self.app(scope, receive, send_wrapper)


class CSRFMiddleware:
    """Double-submit cookie CSRF protection plus an Origin check.

    State-changing requests must send ``X-CSRF-Token`` equal to the CSRF cookie.
    Public widget endpoints (no cookies, token in header) are exempt.
    """

    def __init__(
        self,
        app: ASGIApp,
        *,
        cookie_names: CookieNames,
        allowed_origins: frozenset[str],
        exempt_prefixes: tuple[str, ...] = (),
    ) -> None:
        self.app = app
        self.cookie_names = cookie_names
        self.allowed_origins = allowed_origins
        self.exempt_prefixes = exempt_prefixes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if (
            scope["type"] != "http"
            or scope["method"] in _SAFE_METHODS
            or not scope["path"].startswith("/api/")
            or scope["path"].startswith(self.exempt_prefixes)
        ):
            await self.app(scope, receive, send)
            return

        headers = {k.decode().lower(): v.decode() for k, v in scope["headers"]}
        origin = headers.get("origin")
        if origin is not None and origin not in self.allowed_origins:
            await _reject(scope, receive, send, "origin_not_allowed")
            return

        cookie = SimpleCookie()
        cookie.load(headers.get("cookie", ""))
        cookie_token = (
            cookie[self.cookie_names.csrf].value if self.cookie_names.csrf in cookie else ""
        )
        header_token = headers.get(CSRF_HEADER, "")
        if not cookie_token or not secrets.compare_digest(cookie_token, header_token):
            await _reject(scope, receive, send, "csrf_failed")
            return

        await self.app(scope, receive, send)


async def _reject(scope: Scope, receive: Receive, send: Send, code: str) -> None:
    response = JSONResponse(
        {"error": {"code": code, "message": "CSRF validation failed"}}, status_code=403
    )
    await response(scope, receive, send)


def _is_uuid(value: str) -> bool:
    try:
        uuid.UUID(value)
    except ValueError:
        return False
    return True


class WidgetCORSMiddleware:
    """Cross-origin access for the public widget API only.

    Credentials (cookies) are never allowed cross-origin. Preflights are answered generically
    because the widget key is not visible in a preflight; whether an origin may actually use a
    channel is enforced per request against the company's allowed origins.
    """

    ALLOW_HEADERS = "Content-Type, Authorization"
    ALLOW_METHODS = "GET, POST"

    def __init__(self, app: ASGIApp, *, prefix: str) -> None:
        self.app = app
        self.prefix = prefix

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or not scope["path"].startswith(self.prefix):
            await self.app(scope, receive, send)
            return
        headers = {k.decode().lower(): v.decode() for k, v in scope["headers"]}
        origin = headers.get("origin")

        if scope["method"] == "OPTIONS" and origin and "access-control-request-method" in headers:
            response = Response(
                status_code=204,
                headers={
                    "Access-Control-Allow-Origin": origin,
                    "Access-Control-Allow-Methods": self.ALLOW_METHODS,
                    "Access-Control-Allow-Headers": self.ALLOW_HEADERS,
                    "Access-Control-Max-Age": "600",
                    "Vary": "Origin",
                },
            )
            await response(scope, receive, send)
            return

        async def send_wrapper(message: Message) -> None:
            if message["type"] == "http.response.start" and origin:
                mutable = MutableHeaders(scope=message)
                mutable["Access-Control-Allow-Origin"] = origin
                mutable.append("Vary", "Origin")
            await send(message)

        await self.app(scope, receive, send_wrapper)
