"""Company A can never read or write company B's data, enforced by PostgreSQL itself.

These tests talk to the database as the runtime role ``app_user`` with raw SQL, i.e. *without*
any filtering by the application. They prove that a forgotten WHERE clause cannot leak data.
"""

import uuid

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncEngine

from app.db import get_database
from app.modules.auth.models import User
from tests.isolation.conftest import TENANT_TABLES, Tenants, as_tenant, count

ALL_TABLES = (*TENANT_TABLES, "companies")


def _tenant_column(table: str) -> str:
    return "id" if table == "companies" else "company_id"


@pytest.mark.parametrize("table", ALL_TABLES)
async def test_without_tenant_context_nothing_is_visible(
    table: str, tenants: Tenants, app_engine: AsyncEngine, owner_engine: AsyncEngine
) -> None:
    async with owner_engine.connect() as conn:
        assert await count(conn, f"SELECT count(*) FROM {table}") > 0  # data exists
    async with as_tenant(app_engine, None) as conn:
        assert await count(conn, f"SELECT count(*) FROM {table}") == 0  # default deny


@pytest.mark.parametrize("table", ALL_TABLES)
async def test_tenant_sees_only_own_rows(
    table: str, tenants: Tenants, app_engine: AsyncEngine
) -> None:
    column = _tenant_column(table)
    for own, other in ((tenants.a, tenants.b), (tenants.b, tenants.a)):
        async with as_tenant(app_engine, own) as conn:
            assert await count(conn, f"SELECT count(*) FROM {table}") > 0
            assert (
                await count(conn, f"SELECT count(*) FROM {table} WHERE {column} <> :own", own=own)
                == 0
            )
            assert (
                await count(
                    conn, f"SELECT count(*) FROM {table} WHERE {column} = :other", other=other
                )
                == 0
            )


async def test_cannot_insert_rows_for_another_tenant(
    tenants: Tenants, app_engine: AsyncEngine
) -> None:
    async with as_tenant(app_engine, tenants.a) as conn:
        with pytest.raises(DBAPIError, match="row-level security"):
            await conn.execute(
                text(
                    "INSERT INTO audit_logs (id, company_id, action) "
                    "VALUES (gen_random_uuid(), :b, 'forged')"
                ),
                {"b": tenants.b},
            )
    async with as_tenant(app_engine, tenants.a) as conn:
        with pytest.raises(DBAPIError, match="row-level security"):
            await conn.execute(
                text(
                    "INSERT INTO users (id, company_id, email, role, is_active) "
                    "VALUES (gen_random_uuid(), :b, 'intruder@firma-b.de', 'company_admin', true)"
                ),
                {"b": tenants.b},
            )


@pytest.mark.parametrize(
    "statement",
    [
        "UPDATE users SET full_name = 'Gehackt' WHERE company_id = :b",
        "UPDATE companies SET name = 'Gehackt' WHERE id = :b",
        "DELETE FROM refresh_tokens WHERE company_id = :b",
        "DELETE FROM user_tokens WHERE company_id = :b",
        "DELETE FROM users WHERE company_id = :b",
    ],
)
async def test_cannot_modify_or_delete_other_tenants_rows(
    statement: str, tenants: Tenants, app_engine: AsyncEngine, owner_engine: AsyncEngine
) -> None:
    async with owner_engine.connect() as conn:
        before: str | None = (
            await conn.execute(text("SELECT md5(string_agg(u::text, ',')) FROM users u"))
        ).scalar_one()
        tokens_before = await count(conn, "SELECT count(*) FROM refresh_tokens")

    async with as_tenant(app_engine, tenants.a) as conn:
        result = await conn.execute(text(statement), {"b": tenants.b})
        assert result.rowcount == 0
        await conn.commit()

    async with owner_engine.connect() as conn:
        after: str | None = (
            await conn.execute(text("SELECT md5(string_agg(u::text, ',')) FROM users u"))
        ).scalar_one()
        assert after == before
        assert await count(conn, "SELECT count(*) FROM refresh_tokens") == tokens_before
        name: str = (
            await conn.execute(text("SELECT name FROM companies WHERE id = :b"), {"b": tenants.b})
        ).scalar_one()
        assert name == "Firma B"


async def test_cannot_move_own_rows_into_another_tenant(
    tenants: Tenants, app_engine: AsyncEngine
) -> None:
    async with as_tenant(app_engine, tenants.a) as conn:
        with pytest.raises(DBAPIError, match="row-level security"):
            await conn.execute(
                text("UPDATE users SET company_id = :b WHERE company_id = :a"),
                {"a": tenants.a, "b": tenants.b},
            )


async def test_tenant_context_ends_with_the_transaction(
    tenants: Tenants, app_engine: AsyncEngine
) -> None:
    async with app_engine.connect() as conn:
        async with conn.begin():
            await conn.execute(
                text("SELECT set_config('app.company_id', :cid, true)"), {"cid": str(tenants.a)}
            )
            assert await count(conn, "SELECT count(*) FROM users") > 0
        # Same pooled connection, new transaction: the context is gone.
        async with conn.begin():
            assert await count(conn, "SELECT count(*) FROM users") == 0


async def test_application_session_isolates_even_without_where_clause(
    tenants: Tenants, api: object
) -> None:
    """Simulates a developer forgetting the company filter in application code."""
    async with get_database().app_session() as session:
        await session.set_tenant(tenants.a)
        users = (await session.execute(select(User))).scalars().all()
        assert users
        assert {u.company_id for u in users} == {tenants.a}
        await session.commit()

        # After commit the next transaction re-applies the tenant automatically.
        users = (await session.execute(select(User))).scalars().all()
        assert {u.company_id for u in users} == {tenants.a}

    async with get_database().app_session() as session:
        # A fresh session without tenant sees nothing at all.
        assert (await session.execute(select(User))).scalars().all() == []


async def test_lookup_functions_reveal_only_the_company_id(
    tenants: Tenants, app_engine: AsyncEngine
) -> None:
    async with as_tenant(app_engine, None) as conn:
        company: uuid.UUID | None = (
            await conn.execute(text("SELECT auth_company_for_email('admin@firma-b.de')"))
        ).scalar_one()
        assert company == tenants.b
        assert (
            await conn.execute(text("SELECT auth_company_for_email('niemand@firma-x.de')"))
        ).scalar_one() is None
        # Knowing the id does not grant access: the rows stay invisible.
        assert await count(conn, "SELECT count(*) FROM users") == 0


async def test_random_tenant_id_sees_nothing(tenants: Tenants, app_engine: AsyncEngine) -> None:
    async with as_tenant(app_engine, uuid.uuid4()) as conn:
        for table in ALL_TABLES:
            assert await count(conn, f"SELECT count(*) FROM {table}") == 0


async def test_runtime_role_cannot_switch_off_rls(app_engine: AsyncEngine) -> None:
    async with as_tenant(app_engine, None) as conn:
        with pytest.raises(DBAPIError, match="must be owner"):
            await conn.execute(text("ALTER TABLE users DISABLE ROW LEVEL SECURITY"))
    async with as_tenant(app_engine, None) as conn:
        with pytest.raises(DBAPIError, match=r"permission denied|must be"):
            await conn.execute(text("SET ROLE app_platform"))
