"""Row-Level Security for all tenant tables plus narrow pre-tenant lookup functions.

Revision ID: 0002
Revises: 0001
Create Date: 2026-09-30

Every tenant table is only visible/writable for rows whose ``company_id`` equals the
transaction-local setting ``app.company_id``. Without that setting nothing is visible
(default deny).

A few lookups must happen before the tenant is known (login by e-mail, one-time tokens,
refresh tokens, slug uniqueness). They go through SECURITY DEFINER functions owned by the
NOLOGIN role ``app_auth_lookup`` which may bypass RLS but only has column-level SELECT rights
and only returns a company id or a boolean – never row data.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Tables with a company_id column. tests/isolation/test_rls_catalog.py fails if a tenant table
# is ever created without RLS, so new tables must be added in their own migration.
TENANT_TABLES = ("users", "user_tokens", "refresh_tokens", "audit_logs")
POLICY = "tenant_isolation"

LOOKUP_FUNCTIONS = {
    "auth_company_for_email(text)": """
        CREATE FUNCTION auth_company_for_email(p_email text) RETURNS uuid
        LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $$
            SELECT company_id FROM users WHERE email = lower(p_email)
        $$""",
    "auth_company_for_user_token(text)": """
        CREATE FUNCTION auth_company_for_user_token(p_token_hash text) RETURNS uuid
        LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $$
            SELECT company_id FROM user_tokens WHERE token_hash = p_token_hash
        $$""",
    "auth_company_for_refresh_token(text)": """
        CREATE FUNCTION auth_company_for_refresh_token(p_token_hash text) RETURNS uuid
        LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $$
            SELECT company_id FROM refresh_tokens WHERE token_hash = p_token_hash
        $$""",
    "company_slug_exists(text)": """
        CREATE FUNCTION company_slug_exists(p_slug text) RETURNS boolean
        LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $$
            SELECT EXISTS (SELECT 1 FROM companies WHERE slug = p_slug)
        $$""",
}


def upgrade() -> None:
    op.execute(
        """
        CREATE FUNCTION app_current_company_id() RETURNS uuid
        LANGUAGE sql STABLE AS $$
            SELECT NULLIF(current_setting('app.company_id', true), '')::uuid
        $$
        """
    )
    op.execute("GRANT EXECUTE ON FUNCTION app_current_company_id() TO app_user, app_platform")

    for table in TENANT_TABLES:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY {POLICY} ON {table} "
            "USING (company_id = app_current_company_id()) "
            "WITH CHECK (company_id = app_current_company_id())"
        )

    # The company row itself belongs to its tenant.
    op.execute("ALTER TABLE companies ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE companies FORCE ROW LEVEL SECURITY")
    op.execute(
        f"CREATE POLICY {POLICY} ON companies "
        "USING (id = app_current_company_id()) WITH CHECK (id = app_current_company_id())"
    )

    # Owner role of the lookup functions: cannot log in, bypasses RLS, reads only key columns.
    op.execute(
        """
        DO $$
        BEGIN
            IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'app_auth_lookup') THEN
                CREATE ROLE app_auth_lookup NOLOGIN BYPASSRLS;
            END IF;
        END
        $$
        """
    )
    op.execute("GRANT USAGE ON SCHEMA public TO app_auth_lookup")
    op.execute("GRANT SELECT (company_id, email) ON users TO app_auth_lookup")
    op.execute("GRANT SELECT (company_id, token_hash) ON user_tokens TO app_auth_lookup")
    op.execute("GRANT SELECT (company_id, token_hash) ON refresh_tokens TO app_auth_lookup")
    op.execute("GRANT SELECT (slug) ON companies TO app_auth_lookup")

    for signature, ddl in LOOKUP_FUNCTIONS.items():
        op.execute(ddl)
        op.execute(f"ALTER FUNCTION {signature} OWNER TO app_auth_lookup")
        op.execute(f"REVOKE ALL ON FUNCTION {signature} FROM PUBLIC")
        op.execute(f"GRANT EXECUTE ON FUNCTION {signature} TO app_user")


def downgrade() -> None:
    for signature in LOOKUP_FUNCTIONS:
        op.execute(f"DROP FUNCTION IF EXISTS {signature}")
    op.execute("REVOKE ALL ON ALL TABLES IN SCHEMA public FROM app_auth_lookup")
    op.execute("REVOKE USAGE ON SCHEMA public FROM app_auth_lookup")

    for table in (*TENANT_TABLES, "companies"):
        op.execute(f"DROP POLICY IF EXISTS {POLICY} ON {table}")
        op.execute(f"ALTER TABLE {table} NO FORCE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY")
    op.execute("DROP FUNCTION IF EXISTS app_current_company_id()")
    # The cluster-level role app_auth_lookup is kept; other databases may use it.
