"""Sliding-window rate limiting backed by Redis (in-memory backend for tests).

Uses the common two-window approximation: the previous window's count is weighted by how much
of it still overlaps the sliding window. Unlike plain fixed windows this does not allow a double
burst around a window boundary.
"""

import hashlib
import math
import time
from collections.abc import Awaitable, Callable
from typing import Protocol

from fastapi import Request
from redis.asyncio import Redis

from app.core.errors import TooManyRequests


class RateLimitStore(Protocol):
    async def incr(self, key: str, ttl_seconds: int) -> int:
        """Increment ``key`` (creating it with a TTL) and return the new value."""
        ...

    async def get(self, key: str) -> int: ...

    async def reset(self) -> None: ...


class RedisRateLimitStore:
    def __init__(self, redis: Redis) -> None:
        self.redis = redis

    async def incr(self, key: str, ttl_seconds: int) -> int:
        async with self.redis.pipeline(transaction=True) as pipe:
            pipe.incr(key)
            pipe.expire(key, ttl_seconds, nx=True)
            count, _ = await pipe.execute()
        return int(count)

    async def get(self, key: str) -> int:
        value = await self.redis.get(key)
        return int(value) if value is not None else 0

    async def reset(self) -> None:  # pragma: no cover - not used against real Redis
        return None


class MemoryRateLimitStore:
    def __init__(self) -> None:
        self._counts: dict[str, tuple[int, float]] = {}

    def _live(self, key: str) -> int:
        count, expires = self._counts.get(key, (0, 0.0))
        return count if time.monotonic() < expires else 0

    async def incr(self, key: str, ttl_seconds: int) -> int:
        count = self._live(key) + 1
        expires = self._counts.get(key, (0, 0.0))[1] if count > 1 else 0.0
        self._counts[key] = (count, expires or time.monotonic() + ttl_seconds)
        return count

    async def get(self, key: str) -> int:
        return self._live(key)

    async def reset(self) -> None:
        self._counts.clear()


class RateLimiter:
    def __init__(self, store: RateLimitStore, clock: Callable[[], float] = time.time) -> None:
        self.store = store
        self.clock = clock

    async def check(self, bucket: str, identifier: str, *, limit: int, window_seconds: int) -> None:
        # Identifiers (IPs, e-mails) are hashed so no personal data lands in Redis keys.
        digest = hashlib.sha256(identifier.encode()).hexdigest()[:32]
        now = self.clock()
        window = int(now // window_seconds)
        elapsed = (now % window_seconds) / window_seconds
        prefix = f"rl:{bucket}:{digest}"
        current = await self.store.incr(f"{prefix}:{window}", window_seconds * 2)
        previous = await self.store.get(f"{prefix}:{window - 1}")
        estimated = current + previous * (1.0 - elapsed)
        if estimated > limit:
            retry_after = max(1, math.ceil((1.0 - elapsed) * window_seconds))
            raise TooManyRequests(retry_after=retry_after)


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
