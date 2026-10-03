"""GDPR functions never cross companies: export, retention, deletion and purge."""

import io
import zipfile
from datetime import UTC, datetime, timedelta

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from app.db import get_database
from app.modules.privacy.maintenance import run_maintenance
from app.providers.registry import get_providers
from tests.conftest import PASSWORD, Api
from tests.isolation.conftest import Tenants


async def test_export_contains_only_own_company(tenants: Tenants, api: Api) -> None:
    await api.login("admin@firma-a.de")
    response = await api.get("/api/v1/company/export")
    assert response.status_code == 200
    archive = zipfile.ZipFile(io.BytesIO(response.content))
    content = b"".join(archive.read(name) for name in archive.namelist())
    assert b"Firma A" in content
    # Nothing of B: name, users, FAQ, document text, conversation, internal note, ids.
    for marker in (
        "Firma B",
        "firma-b.de",
        "Geheime Antwort von Firma B",
        "Interne Notiz Firma B",
        str(tenants.b),
    ):
        assert marker.encode() not in content, marker


async def test_deletion_request_affects_only_own_company(
    tenants: Tenants, api: Api, second_browser: Api
) -> None:
    await second_browser.login("admin@firma-b.de")
    await api.login("admin@firma-a.de")
    response = await api.post(
        "/api/v1/company/deletion", {"company_name": "Firma A", "password": PASSWORD}
    )
    assert response.status_code == 202
    # B keeps working; its session was not revoked.
    assert (await second_browser.get("/api/v1/auth/me")).status_code == 200
    assert (await second_browser.post("/api/v1/auth/refresh")).status_code == 204


async def test_name_of_other_company_does_not_confirm_deletion(tenants: Tenants, api: Api) -> None:
    await api.login("admin@firma-a.de")
    response = await api.post(
        "/api/v1/company/deletion", {"company_name": "Firma B", "password": PASSWORD}
    )
    assert response.json()["error"]["code"] == "confirmation_mismatch"


async def test_purge_and_retention_leave_other_company_intact(
    tenants: Tenants, owner_engine: AsyncEngine
) -> None:
    async with owner_engine.begin() as conn:
        await conn.execute(
            text(
                "UPDATE companies SET status = 'deactivated', "
                "deletion_scheduled_for = now() - interval '1 minute' WHERE id = :a"
            ),
            {"a": tenants.a},
        )
        counts_b: dict[str, int] = {
            table: (
                await conn.execute(
                    text(f"SELECT count(*) FROM {table} WHERE company_id = :b"),
                    {"b": tenants.b},
                )
            ).scalar_one()
            for table in ("users", "documents", "chunks", "faq_items", "conversations", "messages")
        }
    report = await run_maintenance(
        get_database(), get_providers().storage, now=datetime.now(UTC) + timedelta(seconds=1)
    )
    assert report.companies_purged == [str(tenants.a)]
    assert report.conversations_deleted == 0  # B's conversation is recent
    async with owner_engine.connect() as conn:
        for table, expected in counts_b.items():
            actual: int = (
                await conn.execute(
                    text(f"SELECT count(*) FROM {table} WHERE company_id = :b"),
                    {"b": tenants.b},
                )
            ).scalar_one()
            assert actual == expected, table
