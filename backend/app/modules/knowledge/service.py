"""Knowledge base use cases: validated, scanned, encrypted uploads and FAQ management."""

import hashlib
import unicodedata
import uuid
from pathlib import PurePath

from fastapi import UploadFile, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.config import Settings
from app.core.errors import AppError, Conflict, NotFound
from app.core.logging import get_logger
from app.db import TenantSession
from app.modules.audit import service as audit
from app.modules.auth.deps import CurrentUser
from app.modules.billing.service import BillingService
from app.modules.knowledge.indexing import company_data_key, file_aad
from app.modules.knowledge.jobs import KnowledgeJobs
from app.modules.knowledge.models import Document, FaqItem, IndexStatus
from app.modules.knowledge.schemas import FaqCreate, FaqUpdate
from app.modules.knowledge.text import UnsupportedFile, detect_type
from app.providers.registry import Providers
from app.providers.scanner import ScannerUnavailable
from app.providers.storage import storage_key

log = get_logger(__name__)


class FileEmpty(AppError):
    code = "file_empty"
    message = "The file is empty"


class FileTooLarge(AppError):
    status_code = status.HTTP_413_CONTENT_TOO_LARGE
    code = "file_too_large"
    message = "The file is too large"


class UnsupportedFileType(AppError):
    status_code = status.HTTP_415_UNSUPPORTED_MEDIA_TYPE
    code = "unsupported_file_type"
    message = "Only PDF and UTF-8 text files are supported"


class MalwareDetected(AppError):
    status_code = status.HTTP_422_UNPROCESSABLE_CONTENT
    code = "malware_detected"
    message = "The file was rejected by the virus scanner"


class ScannerDown(AppError):
    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    code = "scanner_unavailable"
    message = "The virus scanner is not available, please try again later"


def display_filename(raw: str | None) -> str:
    """File names are only shown, never used as paths; strip directories and control chars."""
    name = PurePath((raw or "").replace("\\", "/")).name
    name = "".join(ch for ch in name if unicodedata.category(ch)[0] != "C").strip()
    return (name or "dokument")[:255]


class KnowledgeService:
    def __init__(
        self,
        session: TenantSession,
        providers: Providers,
        settings: Settings,
        jobs: KnowledgeJobs,
    ) -> None:
        self.session = session
        self.providers = providers
        self.settings = settings
        self.jobs = jobs

    # --- documents ---------------------------------------------------------------------

    async def list_documents(self, current: CurrentUser) -> list[Document]:
        result = await self.session.execute(
            select(Document)
            .where(Document.company_id == current.company.id)
            .order_by(Document.created_at.desc())
        )
        return list(result.scalars())

    async def get_document(self, current: CurrentUser, document_id: uuid.UUID) -> Document:
        document = (
            await self.session.execute(
                select(Document).where(
                    Document.id == document_id, Document.company_id == current.company.id
                )
            )
        ).scalar_one_or_none()
        if document is None:
            raise NotFound()
        return document

    async def upload(self, current: CurrentUser, upload: UploadFile, title: str | None) -> Document:
        await BillingService(self.session, self.settings).check_document_limit(current.company.id)
        data = await upload.read(self.settings.max_upload_bytes + 1)
        if not data:
            raise FileEmpty()
        if len(data) > self.settings.max_upload_bytes:
            raise FileTooLarge()
        try:
            doc_type = detect_type(data)
        except UnsupportedFile as exc:
            raise UnsupportedFileType() from exc

        try:
            scan = await self.providers.scanner.scan(data)
        except ScannerUnavailable as exc:
            log.error("malware_scanner_unavailable")
            raise ScannerDown() from exc
        if not scan.clean:
            audit.record(
                self.session,
                company_id=current.company.id,
                actor_user_id=current.user.id,
                action="document.rejected_malware",
                meta={"signature": (scan.signature or "")[:100]},
            )
            await self.session.commit()
            raise MalwareDetected()

        digest = hashlib.sha256(data).hexdigest()
        document_id = uuid.uuid4()
        key = storage_key(current.company.id, document_id)
        filename = display_filename(upload.filename)
        document = Document(
            id=document_id,
            company_id=current.company.id,
            title=(title or "").strip()[:300] or PurePath(filename).stem[:300] or filename,
            doc_type=doc_type,
            original_filename=filename,
            size_bytes=len(data),
            sha256=digest,
            storage_key=key,
            uploaded_by_id=current.user.id,
        )
        self.session.add(document)
        try:
            await self.session.flush()
        except IntegrityError as exc:
            raise Conflict("This file already exists", code="document_duplicate") from exc

        data_key = await company_data_key(self.session, self.providers, current.company)
        ciphertext = self.providers.cipher.encrypt(
            data_key, data, file_aad(current.company.id, document_id)
        )
        await self.providers.storage.put(key, ciphertext)
        audit.record(
            self.session,
            company_id=current.company.id,
            actor_user_id=current.user.id,
            action="document.uploaded",
            entity_type="document",
            entity_id=document_id,
            meta={"doc_type": doc_type.value, "size_bytes": len(data)},
        )
        try:
            await self.session.commit()
        except Exception:
            await self.providers.storage.delete(key)
            raise

        await self.jobs.index_document(current.company.id, document_id)
        await self.session.refresh(document)
        return document

    async def reindex(self, current: CurrentUser, document_id: uuid.UUID) -> Document:
        document = await self.get_document(current, document_id)
        document.status = IndexStatus.PENDING
        document.error_code = None
        await self.session.commit()
        await self.jobs.index_document(current.company.id, document_id)
        await self.session.refresh(document)
        return document

    async def delete_document(self, current: CurrentUser, document_id: uuid.UUID) -> None:
        document = await self.get_document(current, document_id)
        key = document.storage_key
        await self.session.delete(document)  # chunks cascade
        audit.record(
            self.session,
            company_id=current.company.id,
            actor_user_id=current.user.id,
            action="document.deleted",
            entity_type="document",
            entity_id=document_id,
        )
        await self.session.commit()
        await self.providers.storage.delete(key)

    # --- FAQ ---------------------------------------------------------------------------

    async def list_faq(self, current: CurrentUser) -> list[FaqItem]:
        result = await self.session.execute(
            select(FaqItem)
            .where(FaqItem.company_id == current.company.id)
            .order_by(FaqItem.created_at)
        )
        return list(result.scalars())

    async def _get_faq(self, current: CurrentUser, item_id: uuid.UUID) -> FaqItem:
        item = (
            await self.session.execute(
                select(FaqItem).where(
                    FaqItem.id == item_id, FaqItem.company_id == current.company.id
                )
            )
        ).scalar_one_or_none()
        if item is None:
            raise NotFound()
        return item

    async def create_faq(self, current: CurrentUser, data: FaqCreate) -> FaqItem:
        item = FaqItem(
            company_id=current.company.id,
            question=data.question,
            answer=data.answer,
            is_active=data.is_active,
        )
        self.session.add(item)
        await self.session.flush()
        audit.record(
            self.session,
            company_id=current.company.id,
            actor_user_id=current.user.id,
            action="faq.created",
            entity_type="faq_item",
            entity_id=item.id,
        )
        await self.session.commit()
        await self.jobs.index_faq_item(current.company.id, item.id)
        await self.session.refresh(item)
        return item

    async def update_faq(
        self, current: CurrentUser, item_id: uuid.UUID, data: FaqUpdate
    ) -> FaqItem:
        item = await self._get_faq(current, item_id)
        content_changed = False
        if data.question is not None and data.question != item.question:
            item.question, content_changed = data.question, True
        if data.answer is not None and data.answer != item.answer:
            item.answer, content_changed = data.answer, True
        if data.is_active is not None:
            item.is_active = data.is_active
        if content_changed:
            item.status = IndexStatus.PENDING
        audit.record(
            self.session,
            company_id=current.company.id,
            actor_user_id=current.user.id,
            action="faq.updated",
            entity_type="faq_item",
            entity_id=item.id,
        )
        await self.session.commit()
        if content_changed:
            await self.jobs.index_faq_item(current.company.id, item.id)
        # updated_at is generated by the database; reload it explicitly (no lazy IO in async).
        await self.session.refresh(item)
        return item

    async def delete_faq(self, current: CurrentUser, item_id: uuid.UUID) -> None:
        item = await self._get_faq(current, item_id)
        await self.session.delete(item)
        audit.record(
            self.session,
            company_id=current.company.id,
            actor_user_id=current.user.id,
            action="faq.deleted",
            entity_type="faq_item",
            entity_id=item_id,
        )
        await self.session.commit()
