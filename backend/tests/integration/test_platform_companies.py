"""Superadmin area: company list with usage, detail, deactivation and reactivation."""

from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from tests.conftest import PASSWORD, Api
from tests.integration.test_inbox import setup  # noqa: F401
from tests.integration.test_users_and_platform import _create_superadmin
from tests.integration.test_widget import Visitor

ROOT = "root@plattform.de"


async def _platform_login(api: Api, owner_engine: AsyncEngine) -> None:
    await _create_superadmin(owner_engine)
    response = await api.post("/api/v1/platform/auth/login", {"email": ROOT, "password": PASSWORD})
    assert response.status_code == 200, response.text


async def _company_id(owner_engine: AsyncEngine, name: str) -> str:
    async with owner_engine.connect() as conn:
        return str(
            (
                await conn.execute(text("SELECT id FROM companies WHERE name = :n"), {"n": name})
            ).scalar_one()
        )


async def test_company_list_shows_usage_without_contents(
    setup: tuple[Api, Api, str],  # noqa: F811
    app_client: AsyncClient,
    second_browser: Api,
    owner_engine: AsyncEngine,
) -> None:
    _, _, key = setup
    visitor = Visitor(AsyncClient(transport=app_client._transport, base_url="http://testserver"))
    await visitor.start(key)
    await visitor.say("Wie lange dauert der Versand?")
    await second_browser.register_and_verify("b@firma-b.de", company="Firma B")

    platform = second_browser
    await _platform_login(platform, owner_engine)
    overview = (await platform.get("/api/v1/platform/overview")).json()
    assert overview["companies"] == 2
    assert overview["active_companies"] == 2
    assert overview["conversations_30d"] == 1
    assert overview["bot_answers_30d"] == 1

    data = (await platform.get("/api/v1/platform/companies")).json()
    assert data["total"] == 2
    assert [c["name"] for c in data["items"]] == ["Firma B", "Muster GmbH"]  # newest first
    muster = data["items"][1]
    assert muster["active_users"] == 2
    assert muster["conversations_30d"] == 1
    assert muster["bot_answers_30d"] == 1
    assert muster["last_activity_at"] is not None
    assert muster["status"] == "active"
    firma_b = data["items"][0]
    assert firma_b["conversations_30d"] == 0
    assert firma_b["last_activity_at"] is None

    # Only aggregates: no message texts, questions or visitor data anywhere in the response.
    body = (await platform.get(f"/api/v1/platform/companies/{muster['id']}")).text
    assert "Versand" not in body
    assert "DHL" not in body
    detail = (await platform.get(f"/api/v1/platform/companies/{muster['id']}")).json()
    assert [a["email"] for a in detail["admins"]] == ["admin@muster.de"]  # contact, no operators


async def test_company_search_and_status_filter(api: Api, owner_engine: AsyncEngine) -> None:
    await api.register_and_verify("a@alpha.de", company="Alpha Bau GmbH")
    await api.register_and_verify("b@beta.de", company="Beta_Shop")
    await _platform_login(api, owner_engine)

    async def names(path: str) -> list[str]:
        return [c["name"] for c in (await api.get(path)).json()["items"]]

    assert await names("/api/v1/platform/companies?q=alpha") == ["Alpha Bau GmbH"]
    # LIKE wildcards in the search term are taken literally.
    assert await names("/api/v1/platform/companies?q=_") == ["Beta_Shop"]
    assert await names("/api/v1/platform/companies?q=%25") == []
    assert await names("/api/v1/platform/companies?status=deactivated") == []
    response = await api.get("/api/v1/platform/companies?status=gesperrt")
    assert response.status_code == 422


async def test_deactivation_blocks_company_and_is_audited(
    api: Api, second_browser: Api, owner_engine: AsyncEngine
) -> None:
    await api.register_and_verify("admin@muster.de")
    assert (await api.login("admin@muster.de")).status_code == 200
    company_id = await _company_id(owner_engine, "Muster GmbH")

    platform = second_browser
    await _platform_login(platform, owner_engine)
    response = await platform.post(f"/api/v1/platform/companies/{company_id}/deactivate")
    assert response.status_code == 200, response.text
    assert response.json()["status"] == "deactivated"
    assert response.json()["deactivated_at"] is not None

    # The running session ends immediately, refresh tokens are revoked, login is refused.
    assert (await api.get("/api/v1/auth/me")).status_code == 401
    assert (await api.post("/api/v1/auth/refresh")).status_code == 401
    response = await api.login("admin@muster.de")
    assert response.json()["error"]["code"] == "company_deactivated"
    async with owner_engine.connect() as conn:
        active_tokens: int = (
            await conn.execute(text("SELECT count(*) FROM refresh_tokens WHERE revoked_at IS NULL"))
        ).scalar_one()
    assert active_tokens == 0

    # Idempotent: a second deactivation does not create another audit entry.
    await platform.post(f"/api/v1/platform/companies/{company_id}/deactivate")
    response = await platform.post(f"/api/v1/platform/companies/{company_id}/activate")
    assert response.json()["status"] == "active"
    assert response.json()["deactivated_at"] is None
    assert (await api.login("admin@muster.de")).status_code == 200

    detail = (await platform.get(f"/api/v1/platform/companies/{company_id}")).json()
    assert [e["action"] for e in detail["audit"]] == [
        "platform.company_activated",
        "platform.company_deactivated",
    ]


async def test_deactivated_company_widget_is_unavailable(
    setup: tuple[Api, Api, str],  # noqa: F811
    app_client: AsyncClient,
    owner_engine: AsyncEngine,
) -> None:
    admin, _, key = setup
    company_id = await _company_id(owner_engine, "Muster GmbH")
    await admin.post("/api/v1/auth/logout")
    await _platform_login(admin, owner_engine)
    await admin.post(f"/api/v1/platform/companies/{company_id}/deactivate")

    visitor = Visitor(AsyncClient(transport=app_client._transport, base_url="http://testserver"))
    assert (await visitor.config(key)).status_code in {403, 404}


async def test_unknown_company(api: Api, owner_engine: AsyncEngine) -> None:
    await _platform_login(api, owner_engine)
    missing = "00000000-0000-0000-0000-000000000000"
    assert (await api.get(f"/api/v1/platform/companies/{missing}")).status_code == 404
    response = await api.post(f"/api/v1/platform/companies/{missing}/deactivate")
    assert response.status_code == 404


async def test_company_users_cannot_use_platform_endpoints(api: Api) -> None:
    await api.register_and_verify("admin@muster.de")
    await api.login("admin@muster.de")
    for path in ("/api/v1/platform/overview", "/api/v1/platform/companies"):
        assert (await api.get(path)).status_code == 401
    # A tenant access token in the platform cookie is rejected as well.
    api.client.cookies.set("sp_platform_access", api.client.cookies["sp_access"])
    assert (await api.get("/api/v1/platform/companies")).status_code == 401
    company = "00000000-0000-0000-0000-000000000000"
    response = await api.post(f"/api/v1/platform/companies/{company}/deactivate")
    assert response.status_code == 401


async def test_platform_actions_require_csrf(api: Api, owner_engine: AsyncEngine) -> None:
    await api.register_and_verify("admin@muster.de")
    company_id = await _company_id(owner_engine, "Muster GmbH")
    await _platform_login(api, owner_engine)
    response = await api.client.post(f"/api/v1/platform/companies/{company_id}/deactivate")
    assert response.status_code == 403
    async with owner_engine.connect() as conn:
        status: str = (
            await conn.execute(
                text("SELECT status FROM companies WHERE id = :id"), {"id": company_id}
            )
        ).scalar_one()
    assert status == "active"
