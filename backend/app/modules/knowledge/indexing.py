"""Background indexing: decrypt → extract → chunk → embed → store (always inside the tenant)."""

import uuid
from datetime import UTC, datetime

import anyio
from sqlalchemy import delete

from app.config import Settings
from app.core.crypto import DecryptionError
from app.core.logging import get_logger
from app.db import TenantSession
from app.modules.knowledge.models import Chunk, Document, FaqItem, IndexStatus
from app.modules.knowledge.text import ExtractionError, chunk, extract, faq_text
from app.modules.tenancy.models import Company
from app.providers.embeddings import EmbeddingError
from app.providers.registry import Providers

log = get_logger(__name__)


def file_aad(company_id: uuid.UUID, document_id: uuid.UUID) -> bytes:
    """Associated data binding a ciphertext to its tenant and document."""
    return f"supportpilot:file:{company_id}:{document_id}".encode()


async def company_data_key(session: TenantSession, providers: Providers, company: Company) -> bytes:
    """Returns the company's data key, creating (and persisting) it on first use."""
    if company.encrypted_data_key is None:
        company.encrypted_data_key = providers.cipher.new_wrapped_data_key()
        await session.flush()
    return providers.cipher.unwrap_data_key(company.encrypted_data_key)


async def index_document(
    session: TenantSession,
    providers: Providers,
    settings: Settings,
    company_id: uuid.UUID,
    document_id: uuid.UUID,
) -> None:
    await session.set_tenant(company_id)
    document = await session.get(Document, document_id)
    company = await session.get(Company, company_id)
    if document is None or company is None:
        return  # deleted in the meantime
    document.status = IndexStatus.PROCESSING
    await session.commit()

    error: str | None = None
    try:
        blob = await providers.storage.get(document.storage_key)
        data_key = await company_data_key(session, providers, company)
        data = providers.cipher.decrypt(data_key, blob, file_aad(company_id, document_id))
        pages = await anyio.to_thread.run_sync(
            lambda: extract(data, document.doc_type, max_pages=settings.max_pdf_pages)
        )
        drafts = chunk(pages)
        vectors = await providers.embedder.embed([d.content for d in drafts])
    except ExtractionError as exc:
        error = exc.code
    except EmbeddingError:
        error = "embedding_unavailable"
    except (DecryptionError, OSError):
        error = "storage_error"

    if error is not None:
        document.status = IndexStatus.FAILED
        document.error_code = error
        log.warning("document_index_failed", document_id=str(document_id), error=error)
    else:
        # Old chunks are replaced atomically, so a re-index never leaves the document empty.
        await session.execute(delete(Chunk).where(Chunk.document_id == document_id))
        session.add_all(
            Chunk(
                company_id=company_id,
                document_id=document_id,
                ordinal=draft.ordinal,
                content=draft.content,
                page=draft.page,
                token_count=draft.token_count,
                embedding=vector,
                embedding_model=providers.embedder.model_name,
            )
            for draft, vector in zip(drafts, vectors, strict=True)
        )
        document.status = IndexStatus.READY
        document.error_code = None
        document.chunk_count = len(drafts)
        document.page_count = max((p.page or 0 for p in pages), default=0) or None
        document.indexed_at = datetime.now(UTC)
        log.info("document_indexed", document_id=str(document_id), chunks=len(drafts))
    await session.commit()


async def index_faq_item(
    session: TenantSession, providers: Providers, company_id: uuid.UUID, faq_item_id: uuid.UUID
) -> None:
    await session.set_tenant(company_id)
    item = await session.get(FaqItem, faq_item_id)
    if item is None:
        return
    content = faq_text(item.question, item.answer)
    try:
        [vector] = await providers.embedder.embed([content])
    except EmbeddingError:
        item.status = IndexStatus.FAILED
        await session.commit()
        return
    await session.execute(delete(Chunk).where(Chunk.faq_item_id == faq_item_id))
    session.add(
        Chunk(
            company_id=company_id,
            faq_item_id=faq_item_id,
            ordinal=0,
            content=content,
            page=None,
            token_count=max(1, len(content) // 4),
            embedding=vector,
            embedding_model=providers.embedder.model_name,
        )
    )
    item.status = IndexStatus.READY
    item.indexed_at = datetime.now(UTC)
    await session.commit()
