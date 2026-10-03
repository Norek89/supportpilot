import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from app.config import get_settings
from app.core.security import hash_password
from tests.conftest import PASSWORD, Api

ADMIN = "admin@muster.de"
OPERATOR = "operator@muster.de"


async def _invite_and_accept_operator(api: Api) -> None:
    response = await api.post(
        "/api/v1/users", {"email": OPERATOR, "full_name": "Otto Operator", "role": "operator"}
    )
    assert response.status_code == 201, response.text
    token = api.token_from_mail(OPERATOR)
    assert "Einladung" in api.last_mail_to(OPERATOR).subject
    response = await api.post(
        "/api/v1/auth/invitation/accept", {"token": token, "password": "Operator-Passwort-2026"}
    )
    assert response.status_code == 204


async def test_invitation_flow_and_roles(api: Api) -> None:
    await api.register_and_verify(ADMIN)
    await api.login(ADMIN)
    await _invite_and_accept_operator(api)

    response = await api.get("/api/v1/users")
    assert [u["email"] for u in response.json()["items"]] == [ADMIN, OPERATOR]

    await api.post("/api/v1/auth/logout")
    response = await api.login(OPERATOR, "Operator-Passwort-2026")
    assert response.status_code == 200
    assert response.json()["role"] == "operator"

    # Operators may not manage the team.
    assert (await api.get("/api/v1/users")).status_code == 403
    response = await api.post("/api/v1/users", {"email": "x@muster.de"})
    assert response.status_code == 403


async def test_invite_existing_email_conflicts(api: Api) -> None:
    await api.register_and_verify(ADMIN)
    await api.login(ADMIN)
    response = await api.post("/api/v1/users", {"email": ADMIN})
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "email_taken"


async def test_last_admin_cannot_be_removed(api: Api) -> None:
    await api.register_and_verify(ADMIN)
    me = (await api.login(ADMIN)).json()
    response = await api.patch(f"/api/v1/users/{me['id']}", {"role": "operator"})
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "last_admin"
    response = await api.patch(f"/api/v1/users/{me['id']}", {"is_active": False})
    assert response.json()["error"]["code"] == "last_admin"


async def test_deactivated_user_loses_access_immediately(api: Api, second_browser: Api) -> None:
    await api.register_and_verify(ADMIN)
    await api.login(ADMIN)
    await _invite_and_accept_operator(api)
    operator_id = next(
        u["id"] for u in (await api.get("/api/v1/users")).json()["items"] if u["email"] == OPERATOR
    )

    operator = second_browser
    assert (await operator.login(OPERATOR, "Operator-Passwort-2026")).status_code == 200
    assert (await operator.get("/api/v1/auth/me")).status_code == 200

    response = await api.patch(f"/api/v1/users/{operator_id}", {"is_active": False})
    assert response.status_code == 200

    assert (await operator.get("/api/v1/auth/me")).status_code == 401
    assert (await operator.post("/api/v1/auth/refresh")).status_code == 401


async def test_admin_cannot_touch_users_of_other_company(api: Api) -> None:
    await api.register_and_verify("a@firma-a.de", company="Firma A")
    await api.register_and_verify("b@firma-b.de", company="Firma B")

    await api.login("b@firma-b.de")
    user_b = (await api.get("/api/v1/auth/me")).json()["id"]
    await api.post("/api/v1/auth/logout")

    await api.login("a@firma-a.de")
    emails = [u["email"] for u in (await api.get("/api/v1/users")).json()["items"]]
    assert emails == ["a@firma-a.de"]
    response = await api.patch(f"/api/v1/users/{user_b}", {"full_name": "Gehackt"})
    assert response.status_code == 404
    response = await api.post(f"/api/v1/users/{user_b}/resend-invitation")
    assert response.status_code == 404


async def test_deactivated_company_cannot_log_in(api: Api, owner_engine: AsyncEngine) -> None:
    await api.register_and_verify(ADMIN)
    async with owner_engine.begin() as conn:
        await conn.execute(text("UPDATE companies SET status = 'deactivated'"))
    response = await api.login(ADMIN)
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "company_deactivated"


async def _create_superadmin(owner_engine: AsyncEngine) -> None:
    async with owner_engine.begin() as conn:
        await conn.execute(
            text(
                "INSERT INTO platform_admins (id, email, password_hash, is_active) "
                "VALUES (gen_random_uuid(), 'root@plattform.de', :hash, true)"
            ),
            {"hash": hash_password(PASSWORD)},
        )


async def test_platform_admin_login_and_scope_separation(
    api: Api, owner_engine: AsyncEngine
) -> None:
    await _create_superadmin(owner_engine)
    response = await api.post(
        "/api/v1/platform/auth/login", {"email": "root@plattform.de", "password": PASSWORD}
    )
    assert response.status_code == 200, response.text
    assert (await api.get("/api/v1/platform/auth/me")).json()["email"] == "root@plattform.de"

    # A platform token is not a tenant session.
    assert (await api.get("/api/v1/auth/me")).status_code == 401

    # A tenant access token placed in the platform cookie is rejected (wrong scope).
    await api.register_and_verify(ADMIN)
    await api.login(ADMIN)
    tenant_access = api.client.cookies["sp_access"]
    api.client.cookies.set("sp_platform_access", tenant_access)
    assert (await api.get("/api/v1/platform/auth/me")).status_code == 401


@pytest.mark.parametrize(
    "statement",
    [
        "SELECT count(*) FROM platform_admins",
        "SELECT count(*) FROM platform_refresh_tokens",
        "SELECT count(*) FROM platform_audit_logs",
        "SELECT count(*) FROM billing_events",
        "DELETE FROM audit_logs",
        "UPDATE audit_logs SET action = 'x'",
    ],
)
async def test_runtime_role_privileges_are_minimal(statement: str) -> None:
    engine = create_async_engine(str(get_settings().database_url))
    try:
        async with engine.connect() as conn:
            with pytest.raises(DBAPIError, match="permission denied"):
                await conn.execute(text(statement))
    finally:
        await engine.dispose()
