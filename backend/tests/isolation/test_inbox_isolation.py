"""Company A's staff can never see or act on company B's conversations, tickets or live events."""

import asyncio

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from tests.conftest import Api
from tests.isolation.conftest import Tenants


async def _b_ids(owner_engine: AsyncEngine, tenants: Tenants) -> tuple[str, str]:
    async with owner_engine.connect() as conn:
        conversation: object = (
            await conn.execute(
                text("SELECT id FROM conversations WHERE company_id = :b"), {"b": tenants.b}
            )
        ).scalar_one()
        ticket: object = (
            await conn.execute(
                text("SELECT id FROM tickets WHERE company_id = :b"), {"b": tenants.b}
            )
        ).scalar_one()
    return str(conversation), str(ticket)


async def test_lists_only_contain_own_company(tenants: Tenants, api: Api) -> None:
    await api.login("admin@firma-a.de")
    conversations = (await api.get("/api/v1/inbox/conversations?status=all")).json()["items"]
    tickets = (await api.get("/api/v1/tickets")).json()["items"]
    assert len(conversations) == 1
    assert len(tickets) == 1
    assert "Firma B" not in str(conversations)
    assert "Firma B" not in str(tickets)
    assert (await api.get("/api/v1/inbox/summary")).json() == {"waiting": 1, "mine": 0}


async def test_cannot_read_or_act_on_other_companys_conversation(
    tenants: Tenants, api: Api, owner_engine: AsyncEngine
) -> None:
    conversation_b, ticket_b = await _b_ids(owner_engine, tenants)
    await api.login("admin@firma-a.de")
    base = f"/api/v1/inbox/conversations/{conversation_b}"
    assert (await api.get(base)).status_code == 404
    assert (await api.post(f"{base}/takeover")).status_code == 404
    assert (await api.post(f"{base}/messages", {"content": "Hallo von A"})).status_code == 404
    assert (await api.post(f"{base}/release")).status_code == 404
    assert (await api.post(f"{base}/close")).status_code == 404
    assert (await api.get(f"/api/v1/tickets/{ticket_b}")).status_code == 404
    assert (
        await api.patch(f"/api/v1/tickets/{ticket_b}", {"status": "resolved"})
    ).status_code == 404
    assert (
        await api.post(f"/api/v1/tickets/{ticket_b}/notes", {"content": "x"})
    ).status_code == 404

    async with owner_engine.connect() as conn:
        status, ticket_status, notes, foreign = (
            await conn.execute(
                text(
                    "SELECT c.status, t.status, "
                    "(SELECT count(*) FROM ticket_notes n WHERE n.ticket_id = t.id), "
                    "(SELECT count(*) FROM messages m WHERE m.conversation_id = c.id "
                    " AND m.content = 'Hallo von A') "
                    "FROM conversations c JOIN tickets t ON t.conversation_id = c.id "
                    "WHERE c.id = :id"
                ),
                {"id": conversation_b},
            )
        ).one()
    assert (status, ticket_status, notes, foreign) == ("waiting_for_human", "open", 1, 0)


async def test_cannot_assign_ticket_to_user_of_other_company(
    tenants: Tenants, api: Api, owner_engine: AsyncEngine
) -> None:
    async with owner_engine.connect() as conn:
        user_b: object = (
            await conn.execute(
                text("SELECT id FROM users WHERE company_id = :b LIMIT 1"), {"b": tenants.b}
            )
        ).scalar_one()
    await api.login("admin@firma-a.de")
    [ticket] = (await api.get("/api/v1/tickets")).json()["items"]
    response = await api.patch(f"/api/v1/tickets/{ticket['id']}", {"assignee_id": str(user_b)})
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "invalid_assignee"


async def test_live_events_stay_within_the_company(
    tenants: Tenants, api: Api, second_browser: Api, owner_engine: AsyncEngine
) -> None:
    conversation_b, _ = await _b_ids(owner_engine, tenants)
    await api.login("admin@firma-a.de")
    await second_browser.login("admin@firma-b.de")

    async def listen() -> str:
        return (await api.client.get("/api/v1/inbox/stream")).text

    listener = asyncio.create_task(listen())
    await asyncio.sleep(0.3)
    reply = await second_browser.post(
        f"/api/v1/inbox/conversations/{conversation_b}/messages", {"content": "Geheim von B"}
    )
    assert reply.status_code == 201
    body = await listener
    assert "Geheim von B" not in body
    assert conversation_b not in body
