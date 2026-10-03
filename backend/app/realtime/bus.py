"""Publish/subscribe for live updates (ADR 0007): Redis in production, in-memory for tests.

Topics are per conversation (``conversation:<uuid>``). Payloads are small JSON objects; they
contain message content, so topics are never shared across tenants.
"""

import asyncio
import json
from collections import defaultdict
from collections.abc import AsyncIterator
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from typing import Any, Protocol

from redis.asyncio import Redis


def conversation_topic(conversation_id: object) -> str:
    """What the visitor's widget listens to."""
    return f"conversation:{conversation_id}"


def inbox_topic(company_id: object) -> str:
    """What the company's operators listen to (all conversations of that company)."""
    return f"inbox:{company_id}"


class Subscription(Protocol):
    async def get(self, wait_seconds: float) -> dict[str, Any] | None:
        """Next event, or ``None`` if nothing arrived within ``wait_seconds``."""
        ...


class EventBus(Protocol):
    async def publish(self, topic: str, event: dict[str, Any]) -> None: ...

    def subscribe(self, topic: str) -> AbstractAsyncContextManager[Subscription]: ...


class _QueueSubscription:
    def __init__(self, queue: "asyncio.Queue[dict[str, Any]]") -> None:
        self.queue = queue

    async def get(self, wait_seconds: float) -> dict[str, Any] | None:
        try:
            return await asyncio.wait_for(self.queue.get(), timeout=wait_seconds)
        except TimeoutError:
            return None


class MemoryEventBus:
    def __init__(self) -> None:
        self._subscribers: dict[str, set[asyncio.Queue[dict[str, Any]]]] = defaultdict(set)

    async def publish(self, topic: str, event: dict[str, Any]) -> None:
        for queue in list(self._subscribers[topic]):
            queue.put_nowait(event)

    @asynccontextmanager
    async def subscribe(self, topic: str) -> AsyncIterator[Subscription]:
        queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=1000)
        self._subscribers[topic].add(queue)
        try:
            yield _QueueSubscription(queue)
        finally:
            self._subscribers[topic].discard(queue)


class _RedisSubscription:
    def __init__(self, pubsub: Any) -> None:
        self.pubsub = pubsub

    async def get(self, wait_seconds: float) -> dict[str, Any] | None:
        message = await self.pubsub.get_message(
            ignore_subscribe_messages=True, timeout=wait_seconds
        )
        if message is None or message.get("type") != "message":
            return None
        data: dict[str, Any] = json.loads(message["data"])
        return data


class RedisEventBus:
    def __init__(self, redis: Redis) -> None:
        self.redis = redis

    async def publish(self, topic: str, event: dict[str, Any]) -> None:
        await self.redis.publish(topic, json.dumps(event, separators=(",", ":")))

    @asynccontextmanager
    async def subscribe(self, topic: str) -> AsyncIterator[Subscription]:
        pubsub = self.redis.pubsub()
        await pubsub.subscribe(topic)
        try:
            yield _RedisSubscription(pubsub)
        finally:
            await pubsub.unsubscribe(topic)
            await pubsub.aclose()  # type: ignore[no-untyped-call]  # redis stubs lack annotations


_bus: EventBus | None = None


def init_event_bus(bus: EventBus) -> None:
    global _bus
    _bus = bus


def get_event_bus() -> EventBus:
    if _bus is None:
        raise RuntimeError("Event bus not initialised")
    return _bus
