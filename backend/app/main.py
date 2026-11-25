from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from redis.asyncio import Redis

from app.config import RateLimitBackend, Settings, get_settings
from app.core.cookies import cookie_names
from app.core.errors import register_error_handlers
from app.core.logging import configure_logging
from app.core.middleware import (
    CSRFMiddleware,
    RequestIdMiddleware,
    SecurityHeadersMiddleware,
    WidgetCORSMiddleware,
)
from app.core.rate_limit import (
    MemoryRateLimitStore,
    RateLimiter,
    RateLimitStore,
    RedisRateLimitStore,
    init_rate_limiter,
)
from app.db import init_database
from app.mail.sender import init_dispatcher
from app.modules import health
from app.modules.analytics.router import router as analytics_router
from app.modules.auth.router import router as auth_router
from app.modules.billing.provider import init_billing
from app.modules.billing.router import router as billing_router
from app.modules.chat.channels_router import router as channels_router
from app.modules.chat.widget_router import router as widget_router
from app.modules.handover.router import router as handover_router
from app.modules.knowledge.jobs import init_jobs
from app.modules.knowledge.router import router as knowledge_router
from app.modules.platform_admin.router import router as platform_router
from app.modules.privacy.router import router as privacy_router
from app.modules.search.router import router as search_router
from app.modules.users.router import router as users_router
from app.providers.registry import close_providers, init_providers
from app.realtime.bus import MemoryEventBus, RedisEventBus, init_event_bus

API_PREFIX = "/api/v1"
# Public, cookie-less endpoints (chat widget; Stripe webhooks, authenticated by signature) are
# exempt from CSRF checks.
CSRF_EXEMPT_PREFIXES = (f"{API_PREFIX}/widget/", f"{API_PREFIX}/billing/webhook")


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.log_level, json=settings.is_production)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        database = init_database(settings)
        redis: Redis | None = None
        store: RateLimitStore
        if settings.rate_limit_backend == RateLimitBackend.REDIS:
            redis = Redis.from_url(str(settings.redis_url))
            store = RedisRateLimitStore(redis)
        else:
            store = MemoryRateLimitStore()
        init_rate_limiter(RateLimiter(store))
        init_event_bus(RedisEventBus(redis) if redis is not None else MemoryEventBus())
        init_dispatcher(settings)
        init_providers(settings)
        init_jobs(settings)
        init_billing(settings)
        try:
            yield
        finally:
            await close_providers()
            await database.dispose()
            if redis is not None:
                await redis.aclose()

    app = FastAPI(
        title="SupportPilot API",
        version="0.1.0",
        lifespan=lifespan,
        # API docs only outside production.
        docs_url=None if settings.is_production else "/api/docs",
        redoc_url=None,
        openapi_url=None if settings.is_production else "/api/openapi.json",
    )

    register_error_handlers(app)

    # Middleware order: the last added runs first.
    app.add_middleware(
        CSRFMiddleware,
        cookie_names=cookie_names(settings),
        allowed_origins=frozenset({settings.frontend_url.rstrip("/")}),
        exempt_prefixes=CSRF_EXEMPT_PREFIXES,
    )
    app.add_middleware(WidgetCORSMiddleware, prefix=f"{API_PREFIX}/widget/")
    app.add_middleware(SecurityHeadersMiddleware, hsts=settings.is_production)
    app.add_middleware(RequestIdMiddleware)

    app.include_router(health.router)
    app.include_router(auth_router, prefix=API_PREFIX)
    app.include_router(users_router, prefix=API_PREFIX)
    app.include_router(knowledge_router, prefix=API_PREFIX)
    app.include_router(channels_router, prefix=API_PREFIX)
    app.include_router(widget_router, prefix=API_PREFIX)
    app.include_router(handover_router, prefix=API_PREFIX)
    app.include_router(analytics_router, prefix=API_PREFIX)
    app.include_router(privacy_router, prefix=API_PREFIX)
    app.include_router(billing_router, prefix=API_PREFIX)
    app.include_router(search_router, prefix=API_PREFIX)
    app.include_router(platform_router, prefix=API_PREFIX)
    return app
