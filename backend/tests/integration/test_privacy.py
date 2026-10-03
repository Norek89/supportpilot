"""GDPR functions: retention setting and job, data export, deletion with 30-day grace period."""

import io
import json
import uuid
import zipfile
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from app.config import Settings
from app.db import get_database
from app.modules.privacy.maintenance import run_maintenance
from app.providers.registry import get_providers
from tests.conftest import PASSWORD, Api
from tests.integration.test_inbox import OP_PASSWORD, OPERATOR, setup  # noqa: F401
from tests.integration.test_users_and_platform import _create_superadmin
from tests.integration.test_widget import Visitor

ADMIN = "admin@muster.de"


def _visitor(app_client: AsyncClient) -> Visitor:
    return Visitor(AsyncClient(transport=app_client._transport, base_url="http://testserver"))


async def _scalar(owner_engine: AsyncEngine, sql: str, **params: object) -> object:
    async with owner_engine.connect() as conn:
        return (await conn.execute(text(sql), params)).scalar()


# --- retention setting --------------------------------------------------------------------


async def test_retention_setting(api: Api, owner_engine: AsyncEngine) -> None:
    await api.register_and_verify(ADMIN)
    await api.login(ADMIN)
    response = await api.get("/api/v1/company/settings")
    assert response.json() == {"retention_days": 180, "deletion_scheduled_for": None}

    response = await api.patch("/api/v1/company/settings", {"retention_days": 90})
    assert response.status_code == 200
    assert response.json()["retention_days"] == 90
    for invalid in (29, 3651):
        response = await api.patch("/api/v1/company/settings", {"retention_days": invalid})
        assert response.status_code == 422
    meta = await _scalar(
        owner_engine, "SELECT meta FROM audit_logs WHERE action = 'company.retention_changed'"
    )
    assert meta == {"from": 180, "to": 90}


async def test_operators_cannot_use_company_privacy_functions(
    setup: tuple[Api, Api, str],  # noqa: F811
) -> None:
    _, operator, _ = setup
    assert (await operator.get("/api/v1/company/settings")).status_code == 403
    assert (await operator.get("/api/v1/company/export")).status_code == 403
    response = await operator.post(
        "/api/v1/company/deletion", {"company_name": "Muster GmbH", "password": OP_PASSWORD}
    )
    assert response.status_code == 403


# --- export -------------------------------------------------------------------------------


async def test_export_contains_all_company_data_without_secrets(
    setup: tuple[Api, Api, str],  # noqa: F811
    app_client: AsyncClient,
) -> None:
    admin, _, key = setup
    assert (await admin.upload("preise.txt", b"Preisliste: Beratung 90 Euro.")).status_code == 201
    visitor = _visitor(app_client)
    await visitor.start(key)
    await visitor.say("Wie lange dauert der Versand?")

    response = await admin.get("/api/v1/company/export")
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/zip"
    assert "attachment" in response.headers["content-disposition"]
    assert response.headers["cache-control"] == "no-store"

    archive = zipfile.ZipFile(io.BytesIO(response.content))
    names = set(archive.namelist())
    assert {
        "LIESMICH.txt",
        "company.json",
        "users.json",
        "faq.json",
        "documents.json",
        "channels.json",
        "conversations.json",
        "knowledge_gaps.json",
        "audit_log.json",
    } <= names

    company = json.loads(archive.read("company.json"))
    assert company["name"] == "Muster GmbH"
    users = json.loads(archive.read("users.json"))
    assert {u["email"] for u in users} == {ADMIN, OPERATOR}
    raw = b"".join(archive.read(n) for n in names)
    assert b"password" not in raw
    assert b"$argon2" not in raw
    assert b"token_hash" not in raw
    assert b"encrypted_data_key" not in raw

    [document] = json.loads(archive.read("documents.json"))
    assert archive.read(document["file"]) == b"Preisliste: Beratung 90 Euro."
    assert json.loads(archive.read("faq.json"))[0]["question"] == "Wie lange dauert der Versand?"
    [conversation] = json.loads(archive.read("conversations.json"))
    senders = [m["sender"] for m in conversation["messages"]]
    assert senders == ["visitor", "bot"]
    assert conversation["messages"][1]["sources"][0]["title"]


async def test_export_is_audited(api: Api, owner_engine: AsyncEngine) -> None:
    await api.register_and_verify(ADMIN)
    await api.login(ADMIN)
    assert (await api.get("/api/v1/company/export")).status_code == 200
    count = await _scalar(
        owner_engine, "SELECT count(*) FROM audit_logs WHERE action = 'company.exported'"
    )
    assert count == 1


# --- deletion -----------------------------------------------------------------------------


async def test_deletion_requires_exact_name_and_password(api: Api) -> None:
    await api.register_and_verify(ADMIN)
    await api.login(ADMIN)
    response = await api.post(
        "/api/v1/company/deletion", {"company_name": "Muster", "password": PASSWORD}
    )
    assert response.json()["error"]["code"] == "confirmation_mismatch"
    response = await api.post(
        "/api/v1/company/deletion", {"company_name": "Muster GmbH", "password": "falsch-falsch"}
    )
    assert response.json()["error"]["code"] == "invalid_current_password"
    assert (await api.get("/api/v1/auth/me")).status_code == 200  # nothing happened


async def test_deletion_request_blocks_company_and_schedules_purge(
    setup: tuple[Api, Api, str],  # noqa: F811
    app_client: AsyncClient,
) -> None:
    admin, operator, key = setup
    before = datetime.now(UTC)
    response = await admin.post(
        "/api/v1/company/deletion", {"company_name": "Muster GmbH", "password": PASSWORD}
    )
    assert response.status_code == 202, response.text
    scheduled = datetime.fromisoformat(response.json()["deletion_scheduled_for"])
    assert timedelta(days=29, hours=23) < scheduled - before < timedelta(days=30, minutes=1)

    # Signed out everywhere, no new sign-in, widget gone.
    assert (await admin.get("/api/v1/auth/me")).status_code == 401
    assert (await operator.get("/api/v1/auth/me")).status_code == 401
    assert (await operator.post("/api/v1/auth/refresh")).status_code == 401
    assert (await admin.login(ADMIN)).json()["error"]["code"] == "company_deactivated"
    assert (await _visitor(app_client).config(key)).status_code in {403, 404}

    # Every admin is informed, with the date and how to cancel.
    mail = admin.last_mail_to(ADMIN)
    assert "Löschung" in mail.subject
    assert f"{scheduled:%d.%m.%Y}" in mail.text


async def _platform(api: Api, owner_engine: AsyncEngine) -> None:
    await _create_superadmin(owner_engine)
    response = await api.post(
        "/api/v1/platform/auth/login", {"email": "root@plattform.de", "password": PASSWORD}
    )
    assert response.status_code == 200


async def test_platform_can_schedule_and_cancel_deletion(
    api: Api, second_browser: Api, owner_engine: AsyncEngine
) -> None:
    await api.register_and_verify(ADMIN)
    company_id = await _scalar(owner_engine, "SELECT id FROM companies")
    platform = second_browser
    await _platform(platform, owner_engine)

    response = await platform.post(f"/api/v1/platform/companies/{company_id}/schedule-deletion")
    assert response.status_code == 200
    assert response.json()["status"] == "deactivated"
    assert response.json()["deletion_scheduled_for"] is not None
    assert "Löschung" in api.last_mail_to(ADMIN).subject

    # Reactivating cancels the deletion.
    response = await platform.post(f"/api/v1/platform/companies/{company_id}/activate")
    assert response.json()["status"] == "active"
    assert response.json()["deletion_scheduled_for"] is None
    assert (await api.login(ADMIN)).status_code == 200
    actions = [
        e["action"]
        for e in (await platform.get(f"/api/v1/platform/companies/{company_id}")).json()["audit"]
    ]
    assert "platform.company_deletion_scheduled" in actions
    assert "platform.company_deletion_cancelled" in actions


# --- maintenance job ----------------------------------------------------------------------


async def test_retention_job_deletes_only_expired_conversations(
    setup: tuple[Api, Api, str],  # noqa: F811
    app_client: AsyncClient,
    owner_engine: AsyncEngine,
) -> None:
    admin, _, key = setup
    for _ in range(2):
        visitor = _visitor(app_client)
        await visitor.start(key)
        await visitor.say("Kann ich mit Bitcoin bezahlen?")  # handover: ticket + gap
    await admin.patch("/api/v1/company/settings", {"retention_days": 30})
    async with owner_engine.begin() as conn:
        await conn.execute(
            text(
                "UPDATE conversations SET last_message_at = now() - interval '31 days' "
                "WHERE id = (SELECT id FROM conversations ORDER BY started_at LIMIT 1)"
            )
        )

    report = await run_maintenance(get_database(), get_providers().storage)
    assert report.conversations_deleted == 1
    for table, remaining in (
        ("conversations", 1),
        ("tickets", 1),
        ("knowledge_gaps", 1),
    ):
        assert await _scalar(owner_engine, f"SELECT count(*) FROM {table}") == remaining
    # Nothing else of the company is touched.
    assert await _scalar(owner_engine, "SELECT count(*) FROM faq_items") == 1


async def test_retention_follows_each_companys_setting(api: Api, owner_engine: AsyncEngine) -> None:
    await api.register_and_verify("a@firma-a.de", company="Firma A")
    await api.register_and_verify("b@firma-b.de", company="Firma B")
    async with owner_engine.begin() as conn:
        await conn.execute(text("UPDATE companies SET retention_days = 365 WHERE name = 'Firma B'"))
        for name in ("Firma A", "Firma B"):
            await conn.execute(
                text(
                    "INSERT INTO channels (id, company_id, channel_type, public_key, is_enabled) "
                    "SELECT gen_random_uuid(), id, 'web_widget', md5(random()::text), true "
                    "FROM companies WHERE name = :n"
                ),
                {"n": name},
            )
            await conn.execute(
                text(
                    "INSERT INTO conversations (id, company_id, channel_id, status, "
                    "visitor_token_hash, locale, started_at, last_message_at) "
                    "SELECT gen_random_uuid(), c.id, ch.id, 'closed', md5(random()::text), 'de', "
                    "now() - interval '200 days', now() - interval '200 days' "
                    "FROM companies c JOIN channels ch ON ch.company_id = c.id WHERE c.name = :n"
                ),
                {"n": name},
            )
    report = await run_maintenance(get_database(), get_providers().storage)
    assert report.conversations_deleted == 1  # A (180 days) yes, B (365 days) no
    remaining = await _scalar(
        owner_engine,
        "SELECT c.name FROM conversations v JOIN companies c ON c.id = v.company_id",
    )
    assert remaining == "Firma B"


async def test_maintenance_removes_expired_tokens(api: Api, owner_engine: AsyncEngine) -> None:
    await api.register_and_verify(ADMIN)
    await api.login(ADMIN)
    async with owner_engine.begin() as conn:
        await conn.execute(text("UPDATE refresh_tokens SET expires_at = now() - interval '2 days'"))
    tokens_before = await _scalar(owner_engine, "SELECT count(*) FROM user_tokens")
    report = await run_maintenance(get_database(), get_providers().storage)
    assert report.tokens_deleted >= 1
    assert await _scalar(owner_engine, "SELECT count(*) FROM refresh_tokens") == 0
    assert await _scalar(owner_engine, "SELECT count(*) FROM user_tokens") == tokens_before


async def test_due_company_is_purged_completely_with_files(
    api: Api, second_browser: Api, owner_engine: AsyncEngine, settings: Settings
) -> None:
    await api.register_and_verify("a@firma-a.de", company="Firma A")
    await api.login("a@firma-a.de")
    assert (await api.upload("info.txt", b"Oeffnungszeiten: 9 bis 17 Uhr.")).status_code == 201
    await second_browser.register_and_verify("b@firma-b.de", company="Firma B")
    company_a = await _scalar(owner_engine, "SELECT id FROM companies WHERE name = 'Firma A'")
    company_dir = Path(settings.storage_path) / str(company_a)
    assert company_dir.is_dir()
    assert any(company_dir.iterdir())

    response = await api.post(
        "/api/v1/company/deletion", {"company_name": "Firma A", "password": PASSWORD}
    )
    assert response.status_code == 202

    # Within the grace period nothing is deleted.
    report = await run_maintenance(get_database(), get_providers().storage)
    assert report.companies_purged == []
    assert company_dir.is_dir()

    async with owner_engine.begin() as conn:
        await conn.execute(
            text(
                "UPDATE companies SET deletion_scheduled_for = now() - interval '1 minute' "
                "WHERE name = 'Firma A'"
            )
        )
    report = await run_maintenance(get_database(), get_providers().storage)
    assert report.companies_purged == [str(company_a)]
    assert not company_dir.exists()

    # Every table is empty for A; B is untouched.
    async with owner_engine.connect() as conn:
        tables: list[str] = list(
            (
                await conn.execute(
                    text(
                        "SELECT table_name FROM information_schema.columns "
                        "WHERE table_schema = 'public' AND column_name = 'company_id'"
                    )
                )
            ).scalars()
        )
        for table in tables:
            count: int = (
                await conn.execute(
                    text(f"SELECT count(*) FROM {table} WHERE company_id = :a"),
                    {"a": company_a},
                )
            ).scalar_one()
            assert count == 0, table
        assert (await conn.execute(text("SELECT name FROM companies"))).scalars().all() == [
            "Firma B"
        ]
        action: str = (
            await conn.execute(
                text(
                    "SELECT action FROM platform_audit_logs WHERE target_company_id = :a "
                    "ORDER BY created_at DESC LIMIT 1"
                ),
                {"a": company_a},
            )
        ).scalar_one()
    assert action == "platform.company_purged"


@pytest.mark.parametrize("value", ["../etc", "abc"])
async def test_storage_rejects_invalid_company_directory(app: object, value: str) -> None:
    with pytest.raises(ValueError, match=r"badly formed|invalid"):
        await get_providers().storage.delete_company(value)  # type: ignore[arg-type]


async def test_storage_delete_company_ignores_missing_directory(app: object) -> None:
    await get_providers().storage.delete_company(uuid.uuid4())
