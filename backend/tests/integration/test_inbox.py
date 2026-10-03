"""Operator inbox and tickets: handover → ticket → takeover → live reply → release/close."""

import asyncio
import json
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from tests.conftest import Api
from tests.integration.test_widget import SITE, Visitor

ADMIN = "admin@muster.de"
OPERATOR = "op@muster.de"
OP_PASSWORD = "Operator-Passwort-2026"


@pytest.fixture
async def setup(api: Api, second_browser: Api) -> tuple[Api, Api, str]:
    """Admin (api) and operator (second_browser) of one company with an enabled widget."""
    await api.register_and_verify(ADMIN)
    await api.login(ADMIN)
    await api.post(
        "/api/v1/knowledge/faq",
        {"question": "Wie lange dauert der Versand?", "answer": "Zwei Werktage mit DHL."},
    )
    key = (
        await api.patch("/api/v1/channels/widget", {"is_enabled": True, "allowed_origins": [SITE]})
    ).json()["public_key"]
    await api.post("/api/v1/users", {"email": OPERATOR, "role": "operator"})
    await api.post(
        "/api/v1/auth/invitation/accept",
        {"token": api.token_from_mail(OPERATOR), "password": OP_PASSWORD},
    )
    assert (await second_browser.login(OPERATOR, OP_PASSWORD)).status_code == 200
    return api, second_browser, key


@pytest.fixture
def visitor(app_client: AsyncClient) -> Visitor:
    return Visitor(AsyncClient(transport=app_client._transport, base_url="http://testserver"))


async def handed_over(visitor: Visitor, key: str) -> str:
    await visitor.start(key)
    items = (await visitor.say("Kann ich mit Bitcoin bezahlen?")).json()["items"]
    assert items[-1]["handover"] is True
    assert visitor.conversation_id
    return visitor.conversation_id


async def test_handover_creates_ticket_and_knowledge_gap(
    setup: tuple[Api, Api, str], visitor: Visitor, owner_engine: AsyncEngine
) -> None:
    admin, _, key = setup
    conversation_id = await handed_over(visitor, key)

    summary = (await admin.get("/api/v1/inbox/summary")).json()
    assert summary == {"waiting": 1, "mine": 0}
    [item] = (await admin.get("/api/v1/inbox/conversations?status=waiting")).json()["items"]
    assert item["id"] == conversation_id
    assert item["ticket"]["number"] == 1
    assert item["ticket"]["status"] == "open"
    assert item["ticket"]["subject"] == "Kann ich mit Bitcoin bezahlen?"
    assert item["preview_sender"] == "system"

    async with owner_engine.connect() as conn:
        gap = (
            await conn.execute(text("SELECT question, reason, status FROM knowledge_gaps"))
        ).one()
    assert gap == ("Kann ich mit Bitcoin bezahlen?", "low_score", "open")


async def test_visitor_request_creates_ticket_without_gap(
    setup: tuple[Api, Api, str], visitor: Visitor, owner_engine: AsyncEngine
) -> None:
    admin, _, key = setup
    await visitor.start(key)
    await visitor.say("Wie lange dauert der Versand?")  # answered by the bot
    await visitor.client.post(
        f"/api/v1/widget/conversations/{visitor.conversation_id}/handover",
        headers=visitor.headers(),
    )
    [ticket] = (await admin.get("/api/v1/tickets")).json()["items"]
    assert ticket["reason"] == "visitor_request"
    assert ticket["subject"] == "Wie lange dauert der Versand?"
    async with owner_engine.connect() as conn:
        gaps: int = (await conn.execute(text("SELECT count(*) FROM knowledge_gaps"))).scalar_one()
    assert gaps == 0


async def test_full_operator_flow(setup: tuple[Api, Api, str], visitor: Visitor) -> None:
    admin, operator, key = setup
    conversation_id = await handed_over(visitor, key)
    base = f"/api/v1/inbox/conversations/{conversation_id}"

    # Take over: visitor gets a system message, ticket is assigned and pending.
    taken = (await operator.post(f"{base}/takeover")).json()["items"]
    assert [m["sender"] for m in taken] == ["system"]
    detail = (await operator.get(base)).json()
    assert detail["conversation"]["status"] == "human"
    assert detail["conversation"]["assignee_name"] == OPERATOR
    assert detail["ticket"]["status"] == "pending"
    assert (await operator.get("/api/v1/inbox/summary")).json() == {"waiting": 0, "mine": 1}

    # Operator reply reaches the visitor; the bot stays silent on further questions.
    reply = await operator.post(f"{base}/messages", {"content": "Leider nein, nur PayPal."})
    assert reply.status_code == 201
    assert reply.json()["items"][0]["sender"] == "operator"
    items = (await visitor.say("Schade, danke!")).json()["items"]
    assert [m["sender"] for m in items] == ["visitor"]
    history = (
        await visitor.client.get(
            f"/api/v1/widget/conversations/{conversation_id}/messages", headers=visitor.headers()
        )
    ).json()["items"]
    assert "Leider nein, nur PayPal." in [m["content"] for m in history]
    # The visitor never learns who answered (data minimisation).
    assert all("author_name" not in m for m in history)

    # Internal note is visible to staff only.
    ticket_id = detail["ticket"]["id"]
    noted = await operator.post(
        f"/api/v1/tickets/{ticket_id}/notes", {"content": "Bitcoin-FAQ ergänzen"}
    )
    assert noted.json()["notes"][0]["content"] == "Bitcoin-FAQ ergänzen"
    assert "Bitcoin-FAQ" not in json.dumps(history)

    # Close: ticket resolved, visitor informed, further visitor messages refused.
    closed = (await operator.post(f"{base}/close")).json()["items"]
    assert closed[0]["sender"] == "system"
    ticket = (await admin.get(f"/api/v1/tickets/{ticket_id}")).json()
    assert ticket["status"] == "resolved"
    assert ticket["resolved_at"] is not None
    response = await visitor.say("Noch eine Frage")
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "conversation_closed"


async def test_release_back_to_bot_and_reopen_ticket(
    setup: tuple[Api, Api, str], visitor: Visitor
) -> None:
    _, operator, key = setup
    conversation_id = await handed_over(visitor, key)
    base = f"/api/v1/inbox/conversations/{conversation_id}"
    await operator.post(f"{base}/takeover")
    await operator.post(f"{base}/release")

    items = (await visitor.say("Wie lange dauert der Versand?")).json()["items"]
    assert items[-1]["sender"] == "bot"  # the assistant answers again

    # A new handover reopens the same ticket instead of creating a second one.
    await visitor.say("Kann ich mit Bitcoin bezahlen?")
    tickets = (await operator.get("/api/v1/tickets")).json()["items"]
    assert len(tickets) == 1
    assert tickets[0]["status"] == "open"


async def test_reply_implies_takeover(setup: tuple[Api, Api, str], visitor: Visitor) -> None:
    _, operator, key = setup
    await visitor.start(key)
    await visitor.say("Wie lange dauert der Versand?")  # bot conversation, no handover
    base = f"/api/v1/inbox/conversations/{visitor.conversation_id}"
    items = (
        await operator.post(f"{base}/messages", {"content": "Hallo, kann ich helfen?"})
    ).json()["items"]
    assert [m["sender"] for m in items] == ["system", "operator"]
    assert (await operator.get(base)).json()["conversation"]["status"] == "human"


async def test_ticket_updates_and_validation(
    setup: tuple[Api, Api, str], visitor: Visitor, api: Api
) -> None:
    admin, operator, key = setup
    await handed_over(visitor, key)
    [ticket] = (await admin.get("/api/v1/tickets?status=open")).json()["items"]
    op_id = next(
        u["id"]
        for u in (await admin.get("/api/v1/users")).json()["items"]
        if u["email"] == OPERATOR
    )
    updated = await admin.patch(
        f"/api/v1/tickets/{ticket['id']}",
        {"status": "pending", "assignee_id": op_id, "subject": "Zahlung per Bitcoin"},
    )
    assert updated.status_code == 200
    assert updated.json()["assignee_name"] == OPERATOR
    assert updated.json()["subject"] == "Zahlung per Bitcoin"
    mine = (await operator.get("/api/v1/tickets?mine=true")).json()["items"]
    assert [t["id"] for t in mine] == [ticket["id"]]

    unassigned = await admin.patch(f"/api/v1/tickets/{ticket['id']}", {"assignee_id": None})
    assert unassigned.json()["assignee_id"] is None
    bad = await admin.patch(
        f"/api/v1/tickets/{ticket['id']}", {"assignee_id": "00000000-0000-0000-0000-000000000000"}
    )
    assert bad.status_code == 400
    assert bad.json()["error"]["code"] == "invalid_assignee"
    assert (
        await admin.patch(f"/api/v1/tickets/{ticket['id']}", {"status": "erledigt"})
    ).status_code == 422


async def test_ticket_numbers_are_sequential_per_company(
    setup: tuple[Api, Api, str], app_client: AsyncClient
) -> None:
    admin, _, key = setup
    for _ in range(3):
        v = Visitor(AsyncClient(transport=app_client._transport, base_url="http://testserver"))
        await handed_over(v, key)
    numbers = sorted(t["number"] for t in (await admin.get("/api/v1/tickets")).json()["items"])
    assert numbers == [1, 2, 3]


async def test_agents_lists_active_team_members(setup: tuple[Api, Api, str]) -> None:
    _, operator, _ = setup
    names = [a["name"] for a in (await operator.get("/api/v1/inbox/agents")).json()["items"]]
    assert sorted(names) == sorted(["Erika Muster", OPERATOR])  # name, else e-mail


async def test_inbox_requires_staff_login(api: Api) -> None:
    assert (await api.get("/api/v1/inbox/conversations")).status_code == 401
    assert (await api.get("/api/v1/tickets")).status_code == 401
    assert (await api.get("/api/v1/inbox/stream")).status_code == 401


async def test_inbox_stream_delivers_live_events(
    setup: tuple[Api, Api, str], visitor: Visitor
) -> None:
    _, operator, key = setup

    async def listen() -> str:
        response = await operator.client.get("/api/v1/inbox/stream")
        assert response.status_code == 200
        return response.text

    listener = asyncio.create_task(listen())
    await asyncio.sleep(0.3)
    await handed_over(visitor, key)
    body = await listener

    events: list[tuple[str, dict[str, Any]]] = []
    current = ""
    for line in body.splitlines():
        if line.startswith("event: "):
            current = line.removeprefix("event: ")
        elif line.startswith("data: "):
            events.append((current, json.loads(line.removeprefix("data: "))))
    kinds = [kind for kind, _ in events]
    assert "message" in kinds
    assert ("conversation", "waiting_for_human") in [
        (kind, data.get("status")) for kind, data in events
    ]


async def test_operator_reply_reaches_visitor_stream(
    setup: tuple[Api, Api, str], visitor: Visitor
) -> None:
    _, operator, key = setup
    conversation_id = await handed_over(visitor, key)

    async def listen() -> str:
        response = await visitor.client.get(
            f"/api/v1/widget/conversations/{conversation_id}/events", headers=visitor.headers()
        )
        return response.text

    listener = asyncio.create_task(listen())
    await asyncio.sleep(0.3)
    await operator.post(
        f"/api/v1/inbox/conversations/{conversation_id}/messages", {"content": "Ich bin da!"}
    )
    body = await listener
    contents = [
        json.loads(line.removeprefix("data: "))["content"]
        for line in body.splitlines()
        if line.startswith("data: ")
    ]
    assert "Ich bin da!" in contents
