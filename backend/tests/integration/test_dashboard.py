"""Company dashboard: key figures, daily trend and knowledge gaps."""

from datetime import date, timedelta

import pytest
from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from tests.conftest import Api
from tests.integration.test_inbox import setup  # noqa: F401
from tests.integration.test_widget import Visitor


def _new_visitor(app_client: AsyncClient) -> Visitor:
    return Visitor(AsyncClient(transport=app_client._transport, base_url="http://testserver"))


async def _conversation(app_client: AsyncClient, key: str, *questions: str) -> Visitor:
    visitor = _new_visitor(app_client)
    await visitor.start(key)
    for question in questions:
        assert (await visitor.say(question)).status_code == 201
    return visitor


async def test_empty_dashboard(api: Api) -> None:
    await api.register_and_verify("admin@muster.de")
    await api.login("admin@muster.de")
    response = await api.get("/api/v1/dashboard/stats?days=7")
    assert response.status_code == 200, response.text
    stats = response.json()
    assert stats["conversations"] == 0
    assert stats["resolution_rate"] is None
    assert stats["first_response_median_seconds"] is None
    assert len(stats["daily"]) == 7
    assert all(p["conversations"] == 0 for p in stats["daily"])
    gaps = (await api.get("/api/v1/dashboard/knowledge-gaps")).json()
    assert gaps == {"items": [], "total_open": 0}


async def test_figures_reflect_conversations_and_handovers(
    setup: tuple[Api, Api, str],  # noqa: F811
    app_client: AsyncClient,
) -> None:
    admin, operator, key = setup
    # Two conversations answered by the bot, one handed over and answered by the operator.
    await _conversation(app_client, key, "Wie lange dauert der Versand?")
    await _conversation(
        app_client, key, "Wie lange dauert der Versand?", "Wie lange dauert der Versand?"
    )
    handed = await _conversation(app_client, key, "Kann ich mit Bitcoin bezahlen?")
    response = await operator.post(
        f"/api/v1/inbox/conversations/{handed.conversation_id}/messages",
        {"content": "Leider nein, aber per PayPal."},
    )
    assert response.status_code == 201, response.text

    stats = (await admin.get("/api/v1/dashboard/stats?days=30")).json()
    assert stats["period_days"] == 30
    assert stats["conversations"] == 3
    assert stats["handed_over"] == 1
    assert stats["automated"] == 2
    assert stats["resolution_rate"] == pytest.approx(2 / 3, abs=1e-4)
    assert stats["bot_answers"] >= 2
    assert stats["knowledge_gaps"] == 1
    assert stats["open_tickets"] == 1  # pending (taken over by the reply)
    assert stats["waiting"] == 0
    assert stats["first_response_median_seconds"] is not None
    assert stats["first_response_median_seconds"] >= 0
    assert stats["handover_reasons"] == {"low_score": 1}
    assert len(stats["daily"]) == 30
    assert stats["daily"][-1]["conversations"] == 3
    assert stats["daily"][-1]["handed_over"] == 1
    days = [date.fromisoformat(p["day"]) for p in stats["daily"]]
    assert days == sorted(days)
    assert days[-1] - days[0] == timedelta(days=29)

    # Operators see the dashboard too.
    assert (await operator.get("/api/v1/dashboard/stats")).status_code == 200


async def test_old_conversations_fall_outside_the_period(
    setup: tuple[Api, Api, str],  # noqa: F811
    app_client: AsyncClient,
    owner_engine: AsyncEngine,
) -> None:
    admin, _, key = setup
    await _conversation(app_client, key, "Wie lange dauert der Versand?")
    await _conversation(app_client, key, "Wie lange dauert der Versand?")
    async with owner_engine.begin() as conn:
        await conn.execute(
            text(
                "UPDATE conversations SET started_at = now() - interval '20 days' "
                "WHERE id = (SELECT id FROM conversations ORDER BY started_at LIMIT 1)"
            )
        )
    assert (await admin.get("/api/v1/dashboard/stats?days=7")).json()["conversations"] == 1
    stats = (await admin.get("/api/v1/dashboard/stats?days=30")).json()
    assert stats["conversations"] == 2
    assert sum(p["conversations"] for p in stats["daily"]) == 2


async def test_invalid_period_is_rejected(api: Api) -> None:
    await api.register_and_verify("admin@muster.de")
    await api.login("admin@muster.de")
    assert (await api.get("/api/v1/dashboard/stats?days=365")).status_code == 422


async def test_dashboard_requires_login(api: Api) -> None:
    assert (await api.get("/api/v1/dashboard/stats")).status_code == 401
    assert (await api.get("/api/v1/dashboard/knowledge-gaps")).status_code == 401


async def test_knowledge_gaps_are_grouped_by_wording(
    setup: tuple[Api, Api, str],  # noqa: F811
    app_client: AsyncClient,
) -> None:
    admin, _, key = setup
    await _conversation(app_client, key, "Kann ich mit Bitcoin bezahlen?")
    await _conversation(app_client, key, "kann ich mit  bitcoin bezahlen")
    await _conversation(app_client, key, "Kann ich mit Bitcoin bezahlen!!")
    await _conversation(app_client, key, "Gibt es eine Filiale in Hamburg?")

    gaps = (await admin.get("/api/v1/dashboard/knowledge-gaps")).json()
    assert gaps["total_open"] == 4
    first, second = gaps["items"]
    assert first["occurrences"] == 3
    assert first["question"] == "Kann ich mit Bitcoin bezahlen!!"  # most recent wording
    assert first["reason"] == "low_score"
    assert second["occurrences"] == 1
    assert second["question"] == "Gibt es eine Filiale in Hamburg?"


async def test_resolving_a_gap_resolves_its_group(
    setup: tuple[Api, Api, str],  # noqa: F811
    app_client: AsyncClient,
    owner_engine: AsyncEngine,
) -> None:
    admin, operator, key = setup
    await _conversation(app_client, key, "Kann ich mit Bitcoin bezahlen?")
    await _conversation(app_client, key, "Kann ich mit Bitcoin bezahlen")
    await _conversation(app_client, key, "Gibt es eine Filiale in Hamburg?")
    items = (await admin.get("/api/v1/dashboard/knowledge-gaps")).json()["items"]
    bitcoin = next(i for i in items if i["occurrences"] == 2)

    # Only company admins maintain the knowledge base.
    response = await operator.post(f"/api/v1/dashboard/knowledge-gaps/{bitcoin['id']}/resolve")
    assert response.status_code == 403

    response = await admin.post(f"/api/v1/dashboard/knowledge-gaps/{bitcoin['id']}/resolve")
    assert response.status_code == 200
    assert response.json() == {"resolved": 2}
    gaps = (await admin.get("/api/v1/dashboard/knowledge-gaps")).json()
    assert gaps["total_open"] == 1
    assert [i["question"] for i in gaps["items"]] == ["Gibt es eine Filiale in Hamburg?"]

    # Idempotent; the action is audited without personal data.
    response = await admin.post(f"/api/v1/dashboard/knowledge-gaps/{bitcoin['id']}/resolve")
    assert response.json() == {"resolved": 0}
    async with owner_engine.connect() as conn:
        meta: dict[str, int] = (
            await conn.execute(
                text(
                    "SELECT meta FROM audit_logs WHERE action = 'knowledge_gap.resolved' "
                    "ORDER BY created_at LIMIT 1"
                )
            )
        ).scalar_one()
    assert meta == {"count": 2}

    # A question asked again later shows up as a new open gap.
    await _conversation(app_client, key, "Kann ich mit Bitcoin bezahlen?")
    assert (await admin.get("/api/v1/dashboard/knowledge-gaps")).json()["total_open"] == 2


async def test_resolving_unknown_gap_is_not_found(api: Api) -> None:
    await api.register_and_verify("admin@muster.de")
    await api.login("admin@muster.de")
    response = await api.post(
        "/api/v1/dashboard/knowledge-gaps/00000000-0000-0000-0000-000000000000/resolve"
    )
    assert response.status_code == 404
