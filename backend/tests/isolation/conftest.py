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
TENANT_TABLES = ("users", "user_tokens", "refresh_tokens", "audit_logs")


@dataclass(frozen=True)
class Tenants:
    a: uuid.UUID
    b: uuid.UUID


async def _populate(api: Api, admin: str, operator: str, company: str) -> None:
    """Creates rows in every tenant table: users, tokens, refresh tokens, audit log."""
    await api.register_and_verify(admin, company=company)
    assert (await api.login(admin)).status_code == 200
    response = await api.post("/api/v1/users", {"email": operator, "role": "operator"})
    assert response.status_code == 201, response.text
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
