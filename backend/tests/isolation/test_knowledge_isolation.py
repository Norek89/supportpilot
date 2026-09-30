"""Tenant isolation for vector search, documents, FAQ and stored files."""

import uuid
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from app.config import Settings
from app.core.crypto import DecryptionError
from app.db import get_database
from app.modules.knowledge.indexing import file_aad
from app.modules.rag.service import retrieve
from app.providers.registry import get_providers
from tests.conftest import Api
from tests.isolation.conftest import SHARED_TEXT, Tenants, as_tenant, count


async def test_vector_search_never_returns_other_tenants_chunks(tenants: Tenants, api: Api) -> None:
    [vector] = await get_providers().embedder.embed([SHARED_TEXT])
    async with get_database().app_session() as session:
        await session.set_tenant(tenants.a)
        results = await retrieve(session, tenants.a, vector, top_k=50)
        assert results
        assert all("Firma A" in r.content or "Firma A" in r.title for r in results)
        assert not any("Firma B" in r.content for r in results)

        # Even asking with B's company id while the session belongs to A yields nothing:
        # the application filter and RLS disagree, and RLS wins.
        assert await retrieve(session, tenants.b, vector, top_k=50) == []


async def test_raw_similarity_search_is_confined_by_rls(
    tenants: Tenants, app_engine: AsyncEngine
) -> None:
    """No WHERE clause at all: the database alone must hide company B's vectors."""
    async with as_tenant(app_engine, tenants.a) as conn:
        rows: list[uuid.UUID] = list(
            (
                await conn.execute(
                    text(
                        "SELECT company_id FROM chunks ORDER BY embedding <=> "
                        "(SELECT embedding FROM chunks LIMIT 1) LIMIT 100"
                    )
                )
            )
            .scalars()
            .all()
        )
        assert rows
        assert set(rows) == {tenants.a}


async def test_answers_only_use_own_knowledge(tenants: Tenants, api: Api) -> None:
    await api.login("admin@firma-a.de")
    answer = (await api.ask("Geheimfrage von Firma B?")).json()
    for source in answer["sources"]:
        assert "Firma B" not in source["snippet"]
    if answer["answer"]:
        assert "Firma B" not in answer["answer"]


async def test_other_tenants_documents_and_faq_are_not_reachable(
    tenants: Tenants, api: Api, owner_engine: AsyncEngine
) -> None:
    async with owner_engine.connect() as conn:
        doc_b: uuid.UUID = (
            await conn.execute(
                text("SELECT id FROM documents WHERE company_id = :b"), {"b": tenants.b}
            )
        ).scalar_one()
        faq_b: uuid.UUID = (
            await conn.execute(
                text("SELECT id FROM faq_items WHERE company_id = :b"), {"b": tenants.b}
            )
        ).scalar_one()

    await api.login("admin@firma-a.de")
    assert (await api.get(f"/api/v1/knowledge/documents/{doc_b}")).status_code == 404
    assert (await api.post(f"/api/v1/knowledge/documents/{doc_b}/reindex")).status_code == 404
    assert (await api.delete(f"/api/v1/knowledge/documents/{doc_b}")).status_code == 404
    assert (
        await api.patch(f"/api/v1/knowledge/faq/{faq_b}", {"answer": "gehackt"})
    ).status_code == 404
    assert (await api.delete(f"/api/v1/knowledge/faq/{faq_b}")).status_code == 404
    titles = [d["title"] for d in (await api.get("/api/v1/knowledge/documents")).json()["items"]]
    assert titles == ["hotline"]

    async with owner_engine.connect() as conn:
        assert (
            await count(conn, "SELECT count(*) FROM documents WHERE company_id = :b", b=tenants.b)
            == 1
        )
        answer: str = (
            await conn.execute(text("SELECT answer FROM faq_items WHERE id = :id"), {"id": faq_b})
        ).scalar_one()
        assert answer == "Geheime Antwort von Firma B."


async def test_files_are_stored_per_tenant_and_bound_to_their_key(
    tenants: Tenants, api: Api, settings: Settings, owner_engine: AsyncEngine
) -> None:
    async with owner_engine.connect() as conn:
        result = await conn.execute(
            text(
                "SELECT d.company_id, d.id, d.storage_key, c.encrypted_data_key "
                "FROM documents d JOIN companies c ON c.id = d.company_id"
            )
        )
        rows: list[tuple[uuid.UUID, uuid.UUID, str, bytes]] = [tuple(r) for r in result.all()]
    assert len(rows) == 2
    for company_id, document_id, key, _wrapped in rows:
        assert key == f"{company_id}/{document_id}"
        assert (Path(settings.storage_path) / key).is_file()

    (a_company, a_doc, _a_key, a_wrapped), (b_company, b_doc, b_key, b_wrapped) = sorted(
        rows, key=lambda r: r[0] != tenants.a
    )
    providers = get_providers()
    blob_b = await providers.storage.get(b_key)
    key_a = providers.cipher.unwrap_data_key(a_wrapped)
    key_b = providers.cipher.unwrap_data_key(b_wrapped)
    assert key_a != key_b  # one data key per company
    # A's key cannot open B's file, and B's file cannot be passed off as A's document.
    for data_key, aad in ((key_a, file_aad(b_company, b_doc)), (key_b, file_aad(a_company, a_doc))):
        try:
            providers.cipher.decrypt(data_key, blob_b, aad)
        except DecryptionError:
            continue
        raise AssertionError("cross-tenant decryption must fail")
    assert b"Firma B" in providers.cipher.decrypt(key_b, blob_b, file_aad(b_company, b_doc))
