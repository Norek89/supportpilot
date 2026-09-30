"""Public widget API: tenant resolution, origin checks, visitor tokens, answers, handover, SSE."""

import asyncio
import json
from typing import Any

import pytest
from httpx import AsyncClient, Response
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from tests.conftest import ORIGIN, Api

SITE = "https://www.muster-shop.example"
FOREIGN = "https://evil.example"
ADMIN = "admin@muster.de"


class Visitor:
    """A website visitor's browser: no cookies, Origin header of the customer's site."""

    def __init__(self, client: AsyncClient, origin: str = SITE) -> None:
        self.client = client
        self.origin = origin
        self.conversation_id: str | None = None
        self.token: str | None = None

    def headers(self, **extra: str) -> dict[str, str]:
        headers = {"Origin": self.origin, **extra}
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        return headers

    async def config(self, key: str) -> Response:
        return await self.client.get(
            "/api/v1/widget/config", params={"key": key}, headers=self.headers()
        )

    async def start(self, key: str) -> Response:
        response = await self.client.post(
            "/api/v1/widget/conversations", json={"key": key}, headers=self.headers()
        )
        if response.status_code == 201:
            self.conversation_id = response.json()["conversation_id"]
            self.token = response.json()["token"]
        return response

    async def say(self, content: str) -> Response:
        return await self.client.post(
            f"/api/v1/widget/conversations/{self.conversation_id}/messages",
            json={"content": content},
            headers=self.headers(),
        )


@pytest.fixture
async def widget_key(api: Api) -> str:
    await api.register_and_verify(ADMIN)
    await api.login(ADMIN)
    faq = await api.post(
        "/api/v1/knowledge/faq",
        {
            "question": "Wie lange dauert der Versand?",
            "answer": "Der Versand dauert zwei Werktage mit DHL.",
        },
    )
    assert faq.status_code == 201
    response = await api.patch(
        "/api/v1/channels/widget", {"is_enabled": True, "allowed_origins": [SITE]}
    )
    assert response.status_code == 200, response.text
    return str(response.json()["public_key"])


@pytest.fixture
def visitor(app_client: AsyncClient) -> Visitor:
    # Separate cookie-less client so the admin session never leaks into widget calls.
    return Visitor(AsyncClient(transport=app_client._transport, base_url="http://testserver"))


# --- admin configuration -----------------------------------------------------------------


async def test_new_widget_is_disabled_until_configured(api: Api, visitor: Visitor) -> None:
    await api.register_and_verify(ADMIN)
    await api.login(ADMIN)
    channel = (await api.get("/api/v1/channels/widget")).json()
    assert channel["is_enabled"] is False
    assert channel["allowed_origins"] == []
    assert channel["public_key"].startswith("wk_")
    response = await visitor.config(channel["public_key"])
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "widget_unavailable"


@pytest.mark.parametrize(
    "origins",
    [
        ["javascript:alert(1)"],
        ["https://shop.example/pfad"],
        ["ftp://shop.example"],
        ["https://*.example"],
    ],
)
async def test_invalid_origins_are_rejected(api: Api, origins: list[str]) -> None:
    await api.register_and_verify(ADMIN)
    await api.login(ADMIN)
    response = await api.patch("/api/v1/channels/widget", {"allowed_origins": origins})
    assert response.status_code == 422


async def test_origins_are_normalised(api: Api) -> None:
    await api.register_and_verify(ADMIN)
    await api.login(ADMIN)
    response = await api.patch(
        "/api/v1/channels/widget",
        {"allowed_origins": ["HTTPS://Shop.Example/", "https://shop.example"]},
    )
    assert response.json()["allowed_origins"] == ["https://shop.example"]


@pytest.mark.parametrize(
    "look",
    [
        {"color": "red; background:url(x)"},
        {"privacy_url": "javascript:alert(1)"},
        {"title": ""},
    ],
)
async def test_invalid_widget_settings_are_rejected(api: Api, look: dict[str, str]) -> None:
    await api.register_and_verify(ADMIN)
    await api.login(ADMIN)
    response = await api.patch("/api/v1/channels/widget", {"settings": look})
    assert response.status_code == 422


# --- origin & CORS ---------------------------------------------------------------------


async def test_config_for_allowed_origin(widget_key: str, visitor: Visitor) -> None:
    response = await visitor.config(widget_key)
    assert response.status_code == 200
    body = response.json()
    assert body["title"] == "Kundenservice"
    assert body["locale"] == "de"
    assert response.headers["access-control-allow-origin"] == SITE
    assert "access-control-allow-credentials" not in response.headers
    assert "set-cookie" not in response.headers


async def test_foreign_origin_is_refused(widget_key: str, visitor: Visitor) -> None:
    visitor.origin = FOREIGN
    response = await visitor.config(widget_key)
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "origin_not_allowed"
    assert (await visitor.start(widget_key)).status_code == 403


async def test_missing_origin_only_for_same_origin_preview(
    widget_key: str, visitor: Visitor
) -> None:
    no_origin = await visitor.client.get("/api/v1/widget/config", params={"key": widget_key})
    assert no_origin.status_code == 403
    preview = await visitor.client.get(
        "/api/v1/widget/config",
        params={"key": widget_key},
        headers={"Sec-Fetch-Site": "same-origin"},
    )
    assert preview.status_code == 200
    app_origin = await visitor.client.get(
        "/api/v1/widget/config", params={"key": widget_key}, headers={"Origin": ORIGIN}
    )
    assert app_origin.status_code == 200


async def test_preflight_allows_no_credentials(visitor: Visitor) -> None:
    response = await visitor.client.options(
        "/api/v1/widget/conversations",
        headers={
            "Origin": SITE,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type, authorization",
        },
    )
    assert response.status_code == 204
    assert response.headers["access-control-allow-origin"] == SITE
    assert "access-control-allow-credentials" not in response.headers


async def test_cors_is_limited_to_widget_api(api: Api) -> None:
    response = await api.client.options(
        "/api/v1/auth/login",
        headers={"Origin": FOREIGN, "Access-Control-Request-Method": "POST"},
    )
    assert "access-control-allow-origin" not in response.headers


async def test_unknown_key(visitor: Visitor) -> None:
    response = await visitor.config("wk_" + "x" * 32)
    assert response.status_code == 404


async def test_rotated_key_stops_working(api: Api, widget_key: str, visitor: Visitor) -> None:
    new = (await api.post("/api/v1/channels/widget/rotate-key")).json()["public_key"]
    assert new != widget_key
    assert (await visitor.config(widget_key)).status_code == 404
    assert (await visitor.config(new)).status_code == 200


async def test_operator_cannot_configure_widget(api: Api) -> None:
    await api.register_and_verify(ADMIN)
    await api.login(ADMIN)
    await api.post("/api/v1/users", {"email": "op@muster.de", "role": "operator"})
    await api.post(
        "/api/v1/auth/invitation/accept",
        {"token": api.token_from_mail("op@muster.de"), "password": "Operator-Passwort-2026"},
    )
    await api.post("/api/v1/auth/logout")
    await api.login("op@muster.de", "Operator-Passwort-2026")
    assert (await api.get("/api/v1/channels/widget")).status_code == 403


# --- conversation ----------------------------------------------------------------------


async def test_answer_with_sources_is_stored_for_traceability(
    widget_key: str, visitor: Visitor, owner_engine: AsyncEngine
) -> None:
    assert (await visitor.start(widget_key)).status_code == 201
    response = await visitor.say("Wie lange dauert der Versand?")
    assert response.status_code == 201, response.text
    visitor_msg, bot = response.json()["items"]
    assert visitor_msg["sender"] == "visitor"
    assert bot["sender"] == "bot"
    assert "zwei Werktage" in bot["content"]
    assert bot["sources"] == [{"title": "FAQ: Wie lange dauert der Versand?", "page": None}]
    # Internal details never reach the website.
    assert "top_score" not in bot
    assert "score" not in bot["sources"][0]

    async with owner_engine.connect() as conn:
        row = (
            await conn.execute(
                text(
                    "SELECT s.rank, s.score, s.chunk_id IS NOT NULL, s.faq_item_id IS NOT NULL, "
                    "m.llm_model FROM message_sources s JOIN messages m ON m.id = s.message_id"
                )
            )
        ).one()
    rank, score, has_chunk, has_faq, model = row
    assert rank == 1
    assert score > 0
    assert has_chunk
    assert has_faq
    assert model == "fake"

    history = await visitor.client.get(
        f"/api/v1/widget/conversations/{visitor.conversation_id}/messages",
        headers=visitor.headers(),
    )
    assert [m["sender"] for m in history.json()["items"]] == ["visitor", "bot"]


async def test_unknown_question_hands_over_and_bot_stays_silent(
    widget_key: str, visitor: Visitor, owner_engine: AsyncEngine
) -> None:
    await visitor.start(widget_key)
    items = (await visitor.say("Welche Farbe hat Ihr Firmenlogo?")).json()["items"]
    assert items[1]["sender"] == "system"
    assert items[1]["handover"] is True
    assert "Team" in items[1]["content"]
    async with owner_engine.connect() as conn:
        status, reason = (
            await conn.execute(text("SELECT status, handover_reason FROM conversations"))
        ).one()
    assert (status, reason) == ("waiting_for_human", "low_score")

    # While waiting for a human, the bot does not answer anymore.
    items = (await visitor.say("Wie lange dauert der Versand?")).json()["items"]
    assert [m["sender"] for m in items] == ["visitor"]


async def test_visitor_can_ask_for_a_human(widget_key: str, visitor: Visitor) -> None:
    await visitor.start(widget_key)
    response = await visitor.client.post(
        f"/api/v1/widget/conversations/{visitor.conversation_id}/handover",
        headers=visitor.headers(),
    )
    assert response.status_code == 200
    [message] = response.json()["items"]
    assert message["sender"] == "system"
    assert message["handover"] is True
    # Asking again does not duplicate the message.
    again = await visitor.client.post(
        f"/api/v1/widget/conversations/{visitor.conversation_id}/handover",
        headers=visitor.headers(),
    )
    assert again.json()["items"] == []


async def test_markup_is_stored_verbatim_not_interpreted(widget_key: str, visitor: Visitor) -> None:
    await visitor.start(widget_key)
    payload = '<img src=x onerror="alert(1)"><script>alert(2)</script>'
    items = (await visitor.say(payload)).json()["items"]
    assert items[0]["content"] == payload  # rendered as text by the widget (textContent)


# --- visitor token ---------------------------------------------------------------------


async def test_wrong_or_foreign_token_is_rejected(widget_key: str, visitor: Visitor) -> None:
    await visitor.start(widget_key)
    own_id, own_token = visitor.conversation_id, visitor.token

    other = Visitor(visitor.client)
    await other.start(widget_key)

    # Another visitor's token cannot read or write my conversation.
    visitor.token = other.token
    assert (await visitor.say("Hallo")).status_code == 401
    history = await visitor.client.get(
        f"/api/v1/widget/conversations/{own_id}/messages", headers=visitor.headers()
    )
    assert history.status_code == 401

    visitor.token = "falsch-" + "x" * 40
    assert (await visitor.say("Hallo")).status_code == 401
    visitor.token = None
    assert (await visitor.say("Hallo")).status_code == 401

    visitor.token = own_token
    assert (await visitor.say("Hallo")).status_code == 201


async def test_disabling_the_widget_stops_running_conversations(
    api: Api, widget_key: str, visitor: Visitor
) -> None:
    await visitor.start(widget_key)
    await api.patch("/api/v1/channels/widget", {"is_enabled": False})
    assert (await visitor.say("Hallo")).status_code == 404


async def test_message_limits(widget_key: str, visitor: Visitor) -> None:
    await visitor.start(widget_key)
    assert (await visitor.say("x" * 2001)).status_code == 422
    assert (await visitor.say("   ")).status_code == 422
    statuses = [(await visitor.say(f"Nachricht {i}")).status_code for i in range(21)]
    assert statuses[:20] == [201] * 20
    assert statuses[20] == 429


# --- live updates (SSE) ----------------------------------------------------------------


async def test_events_stream_delivers_new_messages(widget_key: str, visitor: Visitor) -> None:
    await visitor.start(widget_key)

    async def listen() -> str:
        # The stream closes after SSE_MAX_SECONDS (1 s in tests); the widget reconnects.
        response = await visitor.client.get(
            f"/api/v1/widget/conversations/{visitor.conversation_id}/events",
            headers=visitor.headers(),
        )
        assert response.status_code == 200
        assert response.headers["content-type"].startswith("text/event-stream")
        return response.text

    listener = asyncio.create_task(listen())
    await asyncio.sleep(0.3)
    await visitor.say("Wie lange dauert der Versand?")
    body = await listener

    events: list[dict[str, Any]] = [
        json.loads(line.removeprefix("data: "))
        for line in body.splitlines()
        if line.startswith("data: ")
    ]
    assert [e["sender"] for e in events] == ["visitor", "bot"]
    assert ": ping" in body  # heartbeat keeps proxies from closing the connection


async def test_events_require_the_visitor_token(widget_key: str, visitor: Visitor) -> None:
    await visitor.start(widget_key)
    visitor.token = None
    response = await visitor.client.get(
        f"/api/v1/widget/conversations/{visitor.conversation_id}/events",
        headers=visitor.headers(),
    )
    assert response.status_code == 401
