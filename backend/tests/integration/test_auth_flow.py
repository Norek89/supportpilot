from datetime import UTC, datetime, timedelta

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from tests.conftest import ORIGIN, PASSWORD, Api

ADMIN = "admin@muster.de"


async def test_register_verify_login_me(api: Api) -> None:
    response = await api.post(
        "/api/v1/auth/register",
        {
            "company_name": "Muster GmbH",
            "email": "Admin@Muster.de",
            "password": PASSWORD,
            "accept_terms": True,
        },
    )
    assert response.status_code == 202

    # Not verified yet → login refused with a specific code.
    response = await api.login(ADMIN)
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "email_not_verified"

    mail = api.last_mail_to(ADMIN)  # address was normalised to lower-case
    assert "bestätigen" in mail.subject
    response = await api.post("/api/v1/auth/verify-email", {"token": api.token_from_mail(ADMIN)})
    assert response.status_code == 204

    response = await api.login(ADMIN)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["email"] == ADMIN
    assert body["role"] == "company_admin"
    assert body["company"]["name"] == "Muster GmbH"
    assert body["company"]["slug"] == "muster-gmbh"
    assert "password_hash" not in body

    set_cookie = response.headers.get_list("set-cookie")
    access = next(c for c in set_cookie if c.startswith("sp_access="))
    refresh = next(c for c in set_cookie if c.startswith("sp_refresh="))
    assert "HttpOnly" in access
    assert "HttpOnly" in refresh
    assert "Path=/api/v1/auth" in refresh

    response = await api.get("/api/v1/auth/me")
    assert response.status_code == 200
    assert response.json()["company"]["default_locale"] == "de"


async def test_verification_token_is_single_use(api: Api) -> None:
    await api.register_and_verify(ADMIN)
    token = api.token_from_mail(ADMIN)
    response = await api.post("/api/v1/auth/verify-email", {"token": token})
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "invalid_token"


async def test_duplicate_registration_does_not_reveal_account(api: Api) -> None:
    await api.register_and_verify(ADMIN)
    response = await api.post(
        "/api/v1/auth/register",
        {
            "company_name": "Andere GmbH",
            "email": ADMIN,
            "password": "Ganz-anderes-Passwort-7",
            "accept_terms": True,
        },
    )
    assert response.status_code == 202  # identical to a fresh registration
    assert "bereits ein Konto" in api.last_mail_to(ADMIN).text


async def test_login_errors_are_indistinguishable(api: Api) -> None:
    await api.register_and_verify(ADMIN)
    wrong_password = await api.login(ADMIN, "falsches-passwort-123")
    unknown_user = await api.login("nobody@muster.de", "falsches-passwort-123")
    assert wrong_password.status_code == unknown_user.status_code == 401
    assert wrong_password.json() == unknown_user.json()


async def test_registration_validation(api: Api) -> None:
    response = await api.post(
        "/api/v1/auth/register",
        {"company_name": "X", "email": "kaputt", "password": "kurz", "accept_terms": False},
    )
    assert response.status_code == 422
    body = response.json()
    assert body["error"]["code"] == "validation_error"
    assert "kurz" not in response.text  # submitted values are never echoed back


async def test_password_may_not_contain_email(api: Api) -> None:
    response = await api.post(
        "/api/v1/auth/register",
        {
            "company_name": "Muster GmbH",
            "email": "erika.muster@muster.de",
            "password": "erika.muster-2026!",
            "accept_terms": True,
        },
    )
    assert response.status_code == 422


async def test_logout_revokes_refresh_token(api: Api) -> None:
    await api.register_and_verify(ADMIN)
    await api.login(ADMIN)
    refresh_cookie = api.client.cookies["sp_refresh"]
    assert (await api.post("/api/v1/auth/logout")).status_code == 204
    api.client.cookies.set("sp_refresh", refresh_cookie, path="/api/v1/auth")
    response = await api.post("/api/v1/auth/refresh")
    assert response.status_code == 401


async def test_refresh_rotates_and_detects_reuse(api: Api, owner_engine: AsyncEngine) -> None:
    await api.register_and_verify(ADMIN)
    await api.login(ADMIN)
    first = api.client.cookies["sp_refresh"]

    response = await api.post("/api/v1/auth/refresh")
    assert response.status_code == 204
    second = api.client.cookies["sp_refresh"]
    assert second
    assert second != first

    # Move the rotation outside the grace window, then replay the old token (theft scenario).
    async with owner_engine.begin() as conn:
        await conn.execute(
            text("UPDATE refresh_tokens SET rotated_at = :ts WHERE rotated_at IS NOT NULL"),
            {"ts": datetime.now(UTC) - timedelta(minutes=5)},
        )
    api.client.cookies.set("sp_refresh", first, path="/api/v1/auth")
    response = await api.post("/api/v1/auth/refresh")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "refresh_reused"

    # The whole family is revoked, so the legitimate newer token is dead too.
    api.client.cookies.set("sp_refresh", second, path="/api/v1/auth")
    response = await api.post("/api/v1/auth/refresh")
    assert response.status_code == 401


async def test_parallel_refresh_within_grace_is_allowed(api: Api) -> None:
    await api.register_and_verify(ADMIN)
    await api.login(ADMIN)
    first = api.client.cookies["sp_refresh"]
    assert (await api.post("/api/v1/auth/refresh")).status_code == 204
    api.client.cookies.set("sp_refresh", first, path="/api/v1/auth")
    assert (await api.post("/api/v1/auth/refresh")).status_code == 204


async def test_password_reset_flow(api: Api) -> None:
    await api.register_and_verify(ADMIN)
    await api.login(ADMIN)
    old_refresh = api.client.cookies["sp_refresh"]

    count_before = len(api.mailer.outbox)
    response = await api.post("/api/v1/auth/password/forgot", {"email": "unknown@muster.de"})
    assert response.status_code == 202
    assert len(api.mailer.outbox) == count_before  # nothing sent, same response

    response = await api.post("/api/v1/auth/password/forgot", {"email": ADMIN})
    assert response.status_code == 202
    token = api.token_from_mail(ADMIN)

    new_password = "Neues-Passwort-2026-sicher"
    response = await api.post(
        "/api/v1/auth/password/reset", {"token": token, "password": new_password}
    )
    assert response.status_code == 204

    # Token is single-use.
    response = await api.post(
        "/api/v1/auth/password/reset", {"token": token, "password": "Noch-ein-Passwort-99"}
    )
    assert response.status_code == 400

    # Existing sessions were revoked.
    api.client.cookies.set("sp_refresh", old_refresh, path="/api/v1/auth")
    assert (await api.post("/api/v1/auth/refresh")).status_code == 401

    assert (await api.login(ADMIN)).status_code == 401
    assert (await api.login(ADMIN, new_password)).status_code == 200


async def test_change_password(api: Api) -> None:
    await api.register_and_verify(ADMIN)
    await api.login(ADMIN)
    response = await api.post(
        "/api/v1/auth/me/password",
        {"current_password": "falsch-falsch-1", "new_password": "Neues-Passwort-2026-sicher"},
    )
    assert response.json()["error"]["code"] == "invalid_current_password"
    response = await api.post(
        "/api/v1/auth/me/password",
        {"current_password": PASSWORD, "new_password": "Neues-Passwort-2026-sicher"},
    )
    assert response.status_code == 204
    assert (await api.get("/api/v1/auth/me")).status_code == 200  # this device stays logged in


async def test_me_requires_authentication(api: Api) -> None:
    response = await api.get("/api/v1/auth/me")
    assert response.status_code == 401
    api.client.cookies.set("sp_access", "not-a-jwt")
    response = await api.get("/api/v1/auth/me")
    assert response.status_code == 401


async def test_csrf_is_enforced(api: Api) -> None:
    await api.csrf()
    body = {"email": ADMIN, "password": PASSWORD}
    response = await api.client.post("/api/v1/auth/login", json=body)
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "csrf_failed"

    response = await api.client.post(
        "/api/v1/auth/login", json=body, headers={"X-CSRF-Token": "wrong"}
    )
    assert response.status_code == 403

    token = api.client.cookies["sp_csrf"]
    response = await api.client.post(
        "/api/v1/auth/login",
        json=body,
        headers={"X-CSRF-Token": token, "Origin": "https://evil.example"},
    )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "origin_not_allowed"

    response = await api.client.post(
        "/api/v1/auth/login", json=body, headers={"X-CSRF-Token": token, "Origin": ORIGIN}
    )
    assert response.status_code == 401  # passed CSRF, failed credentials


async def test_login_is_rate_limited_per_account(api: Api) -> None:
    statuses = [(await api.login(ADMIN, f"falsch-{i}-xxxxx")).status_code for i in range(11)]
    assert statuses[:10] == [401] * 10
    assert statuses[10] == 429


async def test_security_headers(api: Api) -> None:
    response = await api.get("/healthz")
    assert response.status_code == 200
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert "x-request-id" in response.headers


async def test_readiness(api: Api) -> None:
    response = await api.get("/readyz")
    assert response.status_code == 200
