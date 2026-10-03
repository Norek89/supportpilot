"""Guards against future mistakes: the schema itself must enforce tenant isolation.

If someone adds a table with ``company_id`` but forgets RLS, or adds any new table without
classifying it, these tests fail.
"""

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from tests.isolation.conftest import TENANT_TABLES

# Tables that deliberately have no company_id. Adding a table here needs a security review.
PLATFORM_TABLES = {
    "alembic_version",
    "companies",  # RLS on its own id
    "platform_admins",
    "platform_refresh_tokens",
    "platform_audit_logs",
    "billing_events",  # Stripe event ids only (idempotency); app_user has no access
}

LOOKUP_FUNCTIONS = {
    "auth_company_for_email",
    "auth_company_for_user_token",
    "auth_company_for_refresh_token",
    "company_slug_exists",
    "widget_company_for_key",
    "widget_company_for_conversation",
}


async def _rows(engine: AsyncEngine, sql: str) -> list[tuple[object, ...]]:
    async with engine.connect() as conn:
        return [tuple(r) for r in (await conn.execute(text(sql))).all()]


async def test_every_table_is_classified(owner_engine: AsyncEngine) -> None:
    tables = {
        r[0]
        for r in await _rows(
            owner_engine, "SELECT tablename FROM pg_tables WHERE schemaname = 'public'"
        )
    }
    tenant_tables = {
        r[0]
        for r in await _rows(
            owner_engine,
            "SELECT table_name FROM information_schema.columns "
            "WHERE table_schema = 'public' AND column_name = 'company_id'",
        )
    }
    assert tenant_tables == set(TENANT_TABLES)
    unclassified = tables - tenant_tables - PLATFORM_TABLES
    assert not unclassified, f"Tabellen ohne Einordnung (Mandant/Plattform): {unclassified}"


async def test_company_id_is_mandatory(owner_engine: AsyncEngine) -> None:
    nullable = await _rows(
        owner_engine,
        "SELECT table_name FROM information_schema.columns WHERE table_schema = 'public' "
        "AND column_name = 'company_id' AND is_nullable = 'YES'",
    )
    assert nullable == []


async def test_rls_enabled_and_forced_with_read_and_write_policy(
    owner_engine: AsyncEngine,
) -> None:
    for table in (*TENANT_TABLES, "companies"):
        flags = await _rows(
            owner_engine,
            f"SELECT relrowsecurity, relforcerowsecurity FROM pg_class "
            f"WHERE oid = 'public.{table}'::regclass",
        )
        assert flags == [(True, True)], table
        policies = await _rows(
            owner_engine,
            f"SELECT cmd, qual, with_check FROM pg_policies WHERE tablename = '{table}'",
        )
        assert len(policies) == 1, table
        cmd, qual, with_check = policies[0]
        assert cmd == "ALL"
        assert "app_current_company_id()" in str(qual)
        assert "app_current_company_id()" in str(with_check)


async def test_database_roles(owner_engine: AsyncEngine) -> None:
    rows = await _rows(
        owner_engine,
        "SELECT rolname, rolsuper, rolbypassrls, rolcanlogin FROM pg_roles "
        "WHERE rolname IN ('app_user', 'app_platform', 'app_auth_lookup')",
    )
    roles = {r[0]: r[1:] for r in rows}
    assert roles["app_user"] == (False, False, True)
    assert roles["app_platform"] == (False, True, True)
    assert roles["app_auth_lookup"] == (False, True, False)  # cannot log in


async def test_lookup_functions_are_locked_down(owner_engine: AsyncEngine) -> None:
    rows = await _rows(
        owner_engine,
        "SELECT p.proname, p.prosecdef, pg_get_userbyid(p.proowner), p.proconfig::text, "
        "has_function_privilege('public', p.oid, 'EXECUTE'), "
        "has_function_privilege('app_user', p.oid, 'EXECUTE') "
        "FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace "
        "WHERE n.nspname = 'public' AND p.prosecdef",
    )
    assert {r[0] for r in rows} == LOOKUP_FUNCTIONS  # no other SECURITY DEFINER functions
    for name, _secdef, owner, config, public_exec, app_exec in rows:
        assert owner == "app_auth_lookup", name
        assert "search_path=public, pg_temp" in str(config), name
        assert public_exec is False, name
        assert app_exec is True, name


async def test_lookup_role_can_only_read_key_columns(owner_engine: AsyncEngine) -> None:
    rows = await _rows(
        owner_engine,
        "SELECT table_name, column_name FROM information_schema.column_privileges "
        "WHERE grantee = 'app_auth_lookup' AND privilege_type = 'SELECT'",
    )
    assert set(rows) == {
        ("users", "company_id"),
        ("users", "email"),
        ("user_tokens", "company_id"),
        ("user_tokens", "token_hash"),
        ("refresh_tokens", "company_id"),
        ("refresh_tokens", "token_hash"),
        ("companies", "slug"),
        ("channels", "company_id"),
        ("channels", "public_key"),
        ("conversations", "id"),
        ("conversations", "company_id"),
        ("conversations", "visitor_token_hash"),
    }
