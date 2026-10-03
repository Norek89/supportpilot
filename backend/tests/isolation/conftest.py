"""Fixtures for tenant-isolation tests: two fully populated companies A and B."""

import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine, create_async_engine

from app.config import Settings
from tests.conftest import Api

# Every table carrying tenant data. The catalog test guarantees this list stays complete.
TENANT_TABLES = (
    "users",
    "user_tokens",
    "refresh_tokens",
    "audit_logs",
    "documents",
    "faq_items",
    "chunks",
    "channels",
    "conversations",
    "messages",
    "message_sources",
    "tickets",
    "ticket_notes",
    "knowledge_gaps",
    "subscriptions",
)

# Identical knowledge in both companies: vector search must still never cross tenants.
SHARED_TEXT = "Unsere Hotline ist montags bis freitags von 8 bis 18 Uhr erreichbar."


@dataclass(frozen=True)
class Tenants:
    a: uuid.UUID
    b: uuid.UUID


async def _populate(api: Api, admin: str, operator: str, company: str) -> None:
    """Creates rows in every tenant table: users, tokens, sessions, audit log, knowledge."""
    await api.register_and_verify(admin, company=company)
    assert (await api.login(admin)).status_code == 200
    response = await api.post("/api/v1/users", {"email": operator, "role": "operator"})
    assert response.status_code == 201, response.text
    document = await api.upload("hotline.txt", f"{company}: {SHARED_TEXT}".encode())
    assert document.json()["status"] == "ready", document.text
    faq = await api.post(
        "/api/v1/knowledge/faq",
        {"question": f"Geheimfrage von {company}?", "answer": f"Geheime Antwort von {company}."},
    )
    assert faq.status_code == 201, faq.text
    # Widget with one conversation (visitor message, bot answer with sources).
    origin = f"https://{company.lower().replace(' ', '-')}.example"
    widget = await api.patch(
        "/api/v1/channels/widget", {"is_enabled": True, "allowed_origins": [origin]}
    )
    assert widget.status_code == 200, widget.text
    key = widget.json()["public_key"]
    started = await api.client.post(
        "/api/v1/widget/conversations", json={"key": key}, headers={"Origin": origin}
    )
    assert started.status_code == 201, started.text
    body = started.json()
    reply = await api.client.post(
        f"/api/v1/widget/conversations/{body['conversation_id']}/messages",
        json={"content": f"Geheimfrage von {company}?"},
        headers={"Origin": origin, "Authorization": f"Bearer {body['token']}"},
    )
    assert reply.status_code == 201, reply.text
    assert reply.json()["items"][1]["sender"] == "bot", reply.text
    # Unknown question: handover creates a ticket and a knowledge gap; add an internal note.
    handover = await api.client.post(
        f"/api/v1/widget/conversations/{body['conversation_id']}/messages",
        json={"content": "Kann ich mit Bitcoin bezahlen?"},
        headers={"Origin": origin, "Authorization": f"Bearer {body['token']}"},
    )
    assert handover.json()["items"][1]["handover"] is True, handover.text
    tickets = (await api.get("/api/v1/tickets")).json()["items"]
    assert len(tickets) == 1, tickets
    note = await api.post(
        f"/api/v1/tickets/{tickets[0]['id']}/notes", {"content": f"Interne Notiz {company}"}
    )
    assert note.status_code == 201, note.text
    await api.post("/api/v1/auth/logout")


@pytest.fixture
async def tenants(api: Api, owner_engine: AsyncEngine) -> Tenants:
    await _populate(api, "admin@firma-a.de", "operator@firma-a.de", "Firma A")
    await _populate(api, "admin@firma-b.de", "operator@firma-b.de", "Firma B")
    async with owner_engine.connect() as conn:
        result = await conn.execute(text("SELECT name, id FROM companies"))
        rows: dict[str, uuid.UUID] = dict(result.all())
    return Tenants(a=rows["Firma A"], b=rows["Firma B"])


@pytest.fixture
async def app_engine(settings: Settings) -> AsyncIterator[AsyncEngine]:
    """Raw connection as the runtime role app_user, no application code involved."""
    engine = create_async_engine(str(settings.database_url))
    yield engine
    await engine.dispose()


@asynccontextmanager
async def as_tenant(
    engine: AsyncEngine, company_id: uuid.UUID | None
) -> AsyncIterator[AsyncConnection]:
    async with engine.connect() as conn:
        transaction = await conn.begin()
        if company_id is not None:
            await conn.execute(
                text("SELECT set_config('app.company_id', :cid, true)"), {"cid": str(company_id)}
            )
        try:
            yield conn
        finally:
            if transaction.is_active:
                await transaction.rollback()


async def count(conn: AsyncConnection, sql: str, **params: object) -> int:
    return int((await conn.execute(text(sql), params)).scalar_one())
