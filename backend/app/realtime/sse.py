"""Server-Sent Events responses on top of the event bus (ADR 0007)."""

import json
import time
from collections.abc import AsyncIterator

from fastapi.responses import StreamingResponse

from app.config import Settings
from app.realtime.bus import EventBus


def sse_response(bus: EventBus, topic: str, settings: Settings) -> StreamingResponse:
    """Streams bus events as ``event: <type>`` / ``data: <json>``.

    The stream ends after ``sse_max_seconds`` (clients reconnect); comment lines are sent as
    heartbeats so proxies keep the connection open. Callers must release database sessions
    before returning this response.
    """

    async def stream() -> AsyncIterator[str]:
        deadline = time.monotonic() + settings.sse_max_seconds
        async with bus.subscribe(topic) as subscription:
            yield "retry: 3000\n\n"
            while (remaining := deadline - time.monotonic()) > 0:
                event = await subscription.get(
                    wait_seconds=min(settings.sse_heartbeat_seconds, remaining)
                )
                if event is None:
                    yield ": ping\n\n"
                    continue
                data = json.dumps(event["data"], separators=(",", ":"))
                yield f"event: {event['type']}\ndata: {data}\n\n"

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )
