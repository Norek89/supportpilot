import asyncio
import uuid

from app.config import get_settings
from app.db import Database
from app.modules.knowledge.indexing import index_document, index_faq_item
from app.providers.registry import build_providers
from app.worker.celery_app import celery_app


async def _run_document(company_id: uuid.UUID, document_id: uuid.UUID) -> None:
    settings = get_settings()
    database, providers = Database(settings), build_providers(settings)
    try:
        async with database.app_session() as session:
            await index_document(session, providers, settings, company_id, document_id)
    finally:
        await database.dispose()


async def _run_faq(company_id: uuid.UUID, faq_item_id: uuid.UUID) -> None:
    settings = get_settings()
    database, providers = Database(settings), build_providers(settings)
    try:
        async with database.app_session() as session:
            await index_faq_item(session, providers, company_id, faq_item_id)
    finally:
        await database.dispose()


@celery_app.task(name="knowledge.index_document", acks_late=True)
def index_document_task(company_id: str, document_id: str) -> None:
    asyncio.run(_run_document(uuid.UUID(company_id), uuid.UUID(document_id)))


@celery_app.task(name="knowledge.index_faq_item", acks_late=True)
def index_faq_item_task(company_id: str, faq_item_id: str) -> None:
    asyncio.run(_run_faq(uuid.UUID(company_id), uuid.UUID(faq_item_id)))
