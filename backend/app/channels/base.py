"""Channel adapters: how outgoing messages reach the customer on a given channel.

Conversation logic (RAG answer, handover) is channel-independent and lives in
``app.modules.chat.service``. An adapter only delivers. Adding e-mail or WhatsApp later means
adding a ``ChannelType`` and an adapter here, with no change to the conversation logic.
"""

from typing import Any, Protocol

from app.modules.chat.models import ChannelType, Conversation
from app.realtime.bus import EventBus, conversation_topic


class ChannelAdapter(Protocol):
    channel_type: ChannelType

    async def deliver(self, conversation: Conversation, payloads: list[dict[str, Any]]) -> None:
        """Send new messages (already persisted) to the customer."""
        ...


class WebWidgetAdapter:
    """The widget holds an open SSE connection; delivering means publishing to it."""

    channel_type = ChannelType.WEB_WIDGET

    def __init__(self, bus: EventBus) -> None:
        self.bus = bus

    async def deliver(self, conversation: Conversation, payloads: list[dict[str, Any]]) -> None:
        topic = conversation_topic(conversation.id)
        for payload in payloads:
            await self.bus.publish(topic, {"type": "message", "message": payload})


def adapter_for(channel_type: ChannelType, bus: EventBus) -> ChannelAdapter:
    adapters: dict[ChannelType, ChannelAdapter] = {ChannelType.WEB_WIDGET: WebWidgetAdapter(bus)}
    return adapters[channel_type]
