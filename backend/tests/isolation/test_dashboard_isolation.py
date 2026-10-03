"""Dashboard figures and knowledge gaps never mix companies - not even identical questions."""

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from tests.conftest import Api
from tests.isolation.conftest import Tenants


async def _gap_status(owner_engine: AsyncEngine, company_id: object) -> list[str]:
    async with owner_engine.connect() as conn:
        return list(
            (
                await conn.execute(
                    text("SELECT status FROM knowledge_gaps WHERE company_id = :c"),
                    {"c": company_id},
                )
            ).scalars()
        )


async def test_stats_only_count_own_company(tenants: Tenants, api: Api) -> None:
    await api.login("admin@firma-a.de")
    stats = (await api.get("/api/v1/dashboard/stats?days=7")).json()
    # Both companies have exactly one handed-over conversation; B's must not be counted.
    assert stats["conversations"] == 1
    assert stats["handed_over"] == 1
    assert stats["knowledge_gaps"] == 1
    assert stats["open_tickets"] == 1
    assert stats["waiting"] == 1


async def test_identical_questions_are_not_grouped_across_companies(
    tenants: Tenants, api: Api
) -> None:
    await api.login("admin@firma-a.de")
    gaps = (await api.get("/api/v1/dashboard/knowledge-gaps")).json()
    assert gaps["total_open"] == 1
    [group] = gaps["items"]
    assert group["occurrences"] == 1  # B asked the same question, it must not be included


async def test_cannot_resolve_other_companys_gap(
    tenants: Tenants, api: Api, owner_engine: AsyncEngine
) -> None:
    async with owner_engine.connect() as conn:
        gap_b: object = (
            await conn.execute(
                text("SELECT id FROM knowledge_gaps WHERE company_id = :b"), {"b": tenants.b}
            )
        ).scalar_one()
    await api.login("admin@firma-a.de")
    response = await api.post(f"/api/v1/dashboard/knowledge-gaps/{gap_b}/resolve")
    assert response.status_code == 404
    assert await _gap_status(owner_engine, tenants.b) == ["open"]


async def test_resolving_own_gap_leaves_same_question_of_other_company_open(
    tenants: Tenants, api: Api, owner_engine: AsyncEngine
) -> None:
    await api.login("admin@firma-a.de")
    [group] = (await api.get("/api/v1/dashboard/knowledge-gaps")).json()["items"]
    response = await api.post(f"/api/v1/dashboard/knowledge-gaps/{group['id']}/resolve")
    assert response.json() == {"resolved": 1}
    assert await _gap_status(owner_engine, tenants.a) == ["resolved"]
    assert await _gap_status(owner_engine, tenants.b) == ["open"]


async def test_tenant_users_cannot_reach_platform_usage(tenants: Tenants, api: Api) -> None:
    await api.login("admin@firma-a.de")
    assert (await api.get("/api/v1/platform/companies")).status_code == 401
    response = await api.post(f"/api/v1/platform/companies/{tenants.b}/deactivate")
    assert response.status_code == 401
