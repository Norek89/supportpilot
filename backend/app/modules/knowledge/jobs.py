"""Dispatch of indexing work: Celery in production, inline in tests/single-process dev."""

import uuid
from typing import Protocol

import anyio

from app.config import JobExecution, Settings
from app.db import get_database
from app.modules.knowledge.indexing import index_document, index_faq_item
from app.providers.registry import get_providers


class KnowledgeJobs(Protocol):
    async def index_document(self, company_id: uuid.UUID, document_id: uuid.UUID) -> None: ...
    async def index_faq_item(self, company_id: uuid.UUID, faq_item_id: uuid.UUID) -> None: ...


class CeleryJobs:
    async def index_document(self, company_id: uuid.UUID, document_id: uuid.UUID) -> None:
        from app.worker.tasks.knowledge import index_document_task

        await anyio.to_thread.run_sync(index_document_task.delay, str(company_id), str(document_id))

    async def index_faq_item(self, company_id: uuid.UUID, faq_item_id: uuid.UUID) -> None:
        from app.worker.tasks.knowledge import index_faq_item_task

        await anyio.to_thread.run_sync(index_faq_item_task.delay, str(company_id), str(faq_item_id))


class InlineJobs:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    async def index_document(self, company_id: uuid.UUID, document_id: uuid.UUID) -> None:
        async with get_database().app_session() as session:
            await index_document(session, get_providers(), self.settings, company_id, document_id)

    async def index_faq_item(self, company_id: uuid.UUID, faq_item_id: uuid.UUID) -> None:
        async with get_database().app_session() as session:
            await index_faq_item(session, get_providers(), company_id, faq_item_id)


def build_jobs(settings: Settings) -> KnowledgeJobs:
    return CeleryJobs() if settings.job_execution == JobExecution.CELERY else InlineJobs(settings)


_jobs: KnowledgeJobs | None = None


def init_jobs(settings: Settings) -> None:
    global _jobs
    _jobs = build_jobs(settings)


def get_jobs() -> KnowledgeJobs:
    if _jobs is None:
        raise RuntimeError("Jobs not initialised")
    return _jobs
