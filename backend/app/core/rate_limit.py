"""Fixed-window rate limiting backed by Redis (in-memory backend for tests)."""

import hashlib
import time
from collections.abc import Awaitable, Callable
from typing import Protocol

from fastapi import Request
from redis.asyncio import Redis

from app.core.errors import TooManyRequests


class RateLimitStore(Protocol):
    async def hit(self, key: str, window_seconds: int) -> int:
        """Increment the counter for ``key`` and return the new count within the window."""
        ...

    async def reset(self) -> None: ...


class RedisRateLimitStore:
    def __init__(self, redis: Redis) -> None:
        self.redis = redis

    async def hit(self, key: str, window_seconds: int) -> int:
        async with self.redis.pipeline(transaction=True) as pipe:
            pipe.incr(key)
            pipe.expire(key, window_seconds, nx=True)
            count, _ = await pipe.execute()
        return int(count)

    async def reset(self) -> None:  # pragma: no cover - not used against real Redis
        return None


class MemoryRateLimitStore:
    def __init__(self) -> None:
        self._counts: dict[str, tuple[int, float]] = {}

    async def hit(self, key: str, window_seconds: int) -> int:
        now = time.monotonic()
        count, expires = self._counts.get(key, (0, now + window_seconds))
        if now >= expires:
            count, expires = 0, now + window_seconds
        self._counts[key] = (count + 1, expires)
        return count + 1

    async def reset(self) -> None:
        self._counts.clear()


class RateLimiter:
    def __init__(self, store: RateLimitStore) -> None:
        self.store = store

    async def check(self, bucket: str, identifier: str, *, limit: int, window_seconds: int) -> None:
        # Identifiers (IPs, e-mails) are hashed so no personal data lands in Redis keys.
        digest = hashlib.sha256(identifier.encode()).hexdigest()[:32]
        window = int(time.time() // window_seconds)
        count = await self.store.hit(f"rl:{bucket}:{digest}:{window}", window_seconds)
        if count > limit:
            raise TooManyRequests(retry_after=window_seconds)


_limiter: RateLimiter | None = None


def init_rate_limiter(limiter: RateLimiter) -> None:
    global _limiter
    _limiter = limiter


def get_rate_limiter() -> RateLimiter:
    if _limiter is None:
        raise RuntimeError("Rate limiter not initialised")
    return _limiter


def client_ip(request: Request) -> str:
    # Caddy sets X-Forwarded-For; uvicorn's --proxy-headers resolves it into request.client.
    return request.client.host if request.client else "unknown"


def limit_by_ip(
    bucket: str, *, limit: int, window_seconds: int
) -> Callable[[Request], Awaitable[None]]:
    """FastAPI dependency factory limiting requests per client IP."""

    async def dependency(request: Request) -> None:
        await get_rate_limiter().check(
            bucket, client_ip(request), limit=limit, window_seconds=window_seconds
        )

    return dependency
