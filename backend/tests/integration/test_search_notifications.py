"""In-app search and the notification bell."""

from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from tests.conftest import Api
from tests.integration.test_inbox import setup  # noqa: F401
from tests.integration.test_widget import Visitor


def _visitor(app_client: AsyncClient) -> Visitor:
    return Visitor(AsyncClient(transport=app_client._transport, base_url="http://testserver"))


async def _handover(app_client: AsyncClient, key: str, question: str) -> str:
    visitor = _visitor(app_client)
    await visitor.start(key)
    items = (await visitor.say(question)).json()["items"]
    assert items[-1]["handover"] is True
    assert visitor.conversation_id
    return visitor.conversation_id


# --- search -------------------------------------------------------------------------------


async def test_search_finds_faq_conversations_tickets_and_documents(
    setup: tuple[Api, Api, str],  # noqa: F811
    app_client: AsyncClient,
) -> None:
    admin, operator, key = setup
    handed = await _handover(app_client, key, "Kann ich mit Bitcoin bezahlen?")
    visitor = _visitor(app_client)
    await visitor.start(key)
    await visitor.say("Wie lange dauert der Versand nach Österreich?")
    assert (await admin.upload("versandbedingungen.txt", b"Versand mit DHL.")).status_code == 201

    data = (await operator.get("/api/v1/search?q=versand")).json()
    assert [f["title"] for f in data["faq"]] == ["Wie lange dauert der Versand?"]
    assert [d["title"] for d in data["documents"]] == ["versandbedingungen"]
    [conversation] = data["conversations"]
    # The latest matching message of the conversation is shown (here: the assistant's answer).
    assert "Versand" in conversation["snippet"]
    assert conversation["conversation_id"] == conversation["id"]

    tickets = (await operator.get("/api/v1/search?q=Bitcoin")).json()["tickets"]
    assert [t["title"] for t in tickets] == ["#1 Kann ich mit Bitcoin bezahlen?"]
    assert tickets[0]["conversation_id"] == handed
    by_number = (await operator.get("/api/v1/search?q=%231")).json()["tickets"]
    assert [t["title"] for t in by_number] == ["#1 Kann ich mit Bitcoin bezahlen?"]


async def test_search_edge_cases(api: Api) -> None:
    await api.register_and_verify("admin@muster.de")
    await api.login("admin@muster.de")
    await api.post(
        "/api/v1/knowledge/faq",
        {"question": "Gibt es Rabatte?", "answer": "Ja, 10 % für Neukunden."},
    )
    empty: dict[str, list[object]] = {
        "conversations": [],
        "tickets": [],
        "documents": [],
        "faq": [],
    }
    # Too short: no search at all.
    assert (await api.get("/api/v1/search?q=a")).json() == empty
    # Wildcards are literal: "_" must not match every character.
    assert (await api.get("/api/v1/search?q=__")).json() == empty
    assert len((await api.get("/api/v1/search?q=10%20%25")).json()["faq"]) == 1
    assert (await api.get("/api/v1/search?q=" + "x" * 101)).status_code == 422


async def test_search_requires_login(api: Api) -> None:
    assert (await api.get("/api/v1/search?q=versand")).status_code == 401
    assert (await api.get("/api/v1/notifications")).status_code == 401


# --- notifications ------------------------------------------------------------------------


async def test_handover_notifies_the_team_until_seen(
    setup: tuple[Api, Api, str],  # noqa: F811
    app_client: AsyncClient,
) -> None:
    admin, operator, key = setup
    handed = await _handover(app_client, key, "Kann ich mit Bitcoin bezahlen?")

    for user in (admin, operator):
        data = (await user.get("/api/v1/notifications")).json()
        assert data["unread"] == 1
        [item] = data["items"]
        assert (item["kind"], item["number"], item["unread"]) == ("handover", 1, True)
        assert item["title"] == "Kann ich mit Bitcoin bezahlen?"
        assert item["conversation_id"] == handed

    # Marking as read is per user.
    data = (await operator.post("/api/v1/notifications/seen")).json()
    assert data["unread"] == 0
    assert data["items"][0]["unread"] is False
    assert (await admin.get("/api/v1/notifications")).json()["unread"] == 1

    # A new request after that is unread again.
    await _handover(app_client, key, "Liefern Sie in die Schweiz?")
    assert (await operator.get("/api/v1/notifications")).json()["unread"] == 1


async def test_takeover_turns_handover_into_assignment(
    setup: tuple[Api, Api, str],  # noqa: F811
    app_client: AsyncClient,
) -> None:
    admin, operator, key = setup
    handed = await _handover(app_client, key, "Kann ich mit Bitcoin bezahlen?")
    assert (
        await operator.post(f"/api/v1/inbox/conversations/{handed}/takeover")
    ).status_code == 200

    kinds = [i["kind"] for i in (await operator.get("/api/v1/notifications")).json()["items"]]
    assert kinds == ["assigned"]
    # Nothing waits any more, and the ticket is not the admin's.
    assert (await admin.get("/api/v1/notifications")).json()["items"] == []


async def test_failed_documents_notify_admins_only(
    setup: tuple[Api, Api, str],  # noqa: F811
    owner_engine: AsyncEngine,
) -> None:
    admin, operator, _ = setup
    assert (await admin.upload("preise.txt", b"Preisliste 2026.")).status_code == 201
    async with owner_engine.begin() as conn:
        await conn.execute(text("UPDATE documents SET status = 'failed', updated_at = now()"))

    [item] = (await admin.get("/api/v1/notifications")).json()["items"]
    assert (item["kind"], item["title"]) == ("document_failed", "preise")
    assert (await operator.get("/api/v1/notifications")).json()["items"] == []


async def test_old_items_are_not_shown(
    setup: tuple[Api, Api, str],  # noqa: F811
    app_client: AsyncClient,
    owner_engine: AsyncEngine,
) -> None:
    admin, _, key = setup
    await _handover(app_client, key, "Kann ich mit Bitcoin bezahlen?")
    async with owner_engine.begin() as conn:
        await conn.execute(text("UPDATE tickets SET updated_at = now() - interval '15 days'"))
    assert (await admin.get("/api/v1/notifications")).json()["items"] == []
