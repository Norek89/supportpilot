"""Full data export of one company (GDPR Art. 20 data portability) as a ZIP archive.

Contains every record the company owns as JSON plus the original uploaded documents (decrypted).
Derived data (search chunks/embeddings) and secrets (password hashes, token hashes, keys) are
deliberately left out. Runs in the tenant session: RLS guarantees only the own company is read.
"""

import json
import re
import tempfile
import uuid
import zipfile
from collections.abc import Iterator
from datetime import UTC, date, datetime
from enum import Enum
from typing import IO, Any

from sqlalchemy import select

from app.core.crypto import DecryptionError
from app.core.logging import get_logger
from app.db import TenantSession
from app.modules.audit.models import AuditLog
from app.modules.auth.models import User
from app.modules.chat.models import Channel, Conversation, Message, MessageSource
from app.modules.handover.models import KnowledgeGap, Ticket, TicketNote
from app.modules.knowledge.indexing import company_data_key, file_aad
from app.modules.knowledge.models import Document, FaqItem
from app.modules.tenancy.models import Company
from app.providers.registry import Providers

log = get_logger(__name__)

README = """SupportPilot – Datenexport
==========================

Unternehmen: {name}
Erstellt am: {created} (UTC)

Inhalt
------
company.json           Stammdaten und Einstellungen des Unternehmens
users.json             Teammitglieder (ohne Passwörter)
faq.json               FAQ-Einträge
documents.json         Metadaten der hochgeladenen Dokumente
documents/             Die hochgeladenen Originaldateien (entschlüsselt)
channels.json          Einstellungen des Website-Chats
conversations.json     Gespräche mit allen Nachrichten, verwendeten Quellen, Ticket und Notizen
knowledge_gaps.json    Unbeantwortete Kundenfragen
audit_log.json         Protokoll der administrativen Aktionen

Nicht enthalten sind abgeleitete Daten (Suchindex/Embeddings) und Geheimnisse
(Passwort- und Token-Hashes, Schlüssel). Alle Zeitangaben in UTC (ISO 8601).
"""

_SAFE_NAME = re.compile(r"[^A-Za-z0-9._-]+")


def _json_default(value: Any) -> Any:
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, uuid.UUID):
        return str(value)
    if isinstance(value, Enum):
        return value.value
    raise TypeError(f"not serialisable: {type(value).__name__}")


def _dump(data: Any) -> bytes:
    return json.dumps(data, ensure_ascii=False, indent=2, default=_json_default).encode()


def _row(obj: Any, fields: tuple[str, ...]) -> dict[str, Any]:
    return {field: getattr(obj, field) for field in fields}


class CompanyExporter:
    def __init__(self, session: TenantSession, providers: Providers) -> None:
        self.session = session
        self.providers = providers

    async def _all[T](self, model: type[T], company_id: uuid.UUID, *order: Any) -> list[T]:
        query = select(model).where(model.company_id == company_id)  # type: ignore[attr-defined]
        return list((await self.session.execute(query.order_by(*order))).scalars())

    async def write(self, company: Company, target: IO[bytes]) -> None:
        cid = company.id
        with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            archive.writestr(
                "LIESMICH.txt",
                README.format(name=company.name, created=datetime.now(UTC).isoformat()),
            )
            archive.writestr(
                "company.json",
                _dump(
                    _row(
                        company,
                        (
                            "id",
                            "name",
                            "slug",
                            "status",
                            "default_locale",
                            "retention_days",
                            "retrieval_threshold",
                            "llm_model",
                            "created_at",
                            "deletion_scheduled_for",
                        ),
                    )
                ),
            )
            users = await self._all(User, cid, User.created_at)
            archive.writestr(
                "users.json",
                _dump(
                    [
                        _row(
                            u,
                            (
                                "id",
                                "email",
                                "full_name",
                                "role",
                                "is_active",
                                "email_verified_at",
                                "last_login_at",
                                "created_at",
                            ),
                        )
                        for u in users
                    ]
                ),
            )
            faq = await self._all(FaqItem, cid, FaqItem.created_at)
            archive.writestr(
                "faq.json",
                _dump(
                    [_row(f, ("id", "question", "answer", "is_active", "created_at")) for f in faq]
                ),
            )
            await self._documents(company, archive)
            channels = await self._all(Channel, cid, Channel.created_at)
            archive.writestr(
                "channels.json",
                _dump(
                    [
                        _row(
                            c,
                            (
                                "id",
                                "channel_type",
                                "is_enabled",
                                "allowed_origins",
                                "settings",
                                "created_at",
                            ),
                        )
                        for c in channels
                    ]
                ),
            )
            archive.writestr("conversations.json", _dump(await self._conversations(cid)))
            gaps = await self._all(KnowledgeGap, cid, KnowledgeGap.created_at)
            archive.writestr(
                "knowledge_gaps.json",
                _dump(
                    [
                        _row(
                            g,
                            ("id", "conversation_id", "question", "reason", "status", "created_at"),
                        )
                        for g in gaps
                    ]
                ),
            )
            audit = await self._all(AuditLog, cid, AuditLog.created_at)
            archive.writestr(
                "audit_log.json",
                _dump(
                    [
                        _row(
                            a,
                            (
                                "action",
                                "actor_user_id",
                                "entity_type",
                                "entity_id",
                                "meta",
                                "created_at",
                            ),
                        )
                        for a in audit
                    ]
                ),
            )

    async def _documents(self, company: Company, archive: zipfile.ZipFile) -> None:
        documents = await self._all(Document, company.id, Document.created_at)
        meta = []
        data_key = (
            await company_data_key(self.session, self.providers, company) if documents else b""
        )
        for doc in documents:
            entry = _row(
                doc,
                (
                    "id",
                    "title",
                    "doc_type",
                    "original_filename",
                    "size_bytes",
                    "sha256",
                    "status",
                    "page_count",
                    "created_at",
                ),
            )
            name = _SAFE_NAME.sub("_", doc.original_filename).strip("._")[:120] or "dokument"
            path = f"documents/{doc.id}-{name}"
            try:
                blob = await self.providers.storage.get(doc.storage_key)
                archive.writestr(
                    path,
                    self.providers.cipher.decrypt(data_key, blob, file_aad(company.id, doc.id)),
                )
                entry["file"] = path
            except (OSError, DecryptionError):
                log.warning("export_document_unavailable", document_id=str(doc.id))
                entry["file"] = None
            meta.append(entry)
        archive.writestr("documents.json", _dump(meta))

    async def _conversations(self, cid: uuid.UUID) -> list[dict[str, Any]]:
        conversations = await self._all(Conversation, cid, Conversation.started_at)
        messages = await self._all(Message, cid, Message.created_at, Message.id)
        sources = await self._all(MessageSource, cid, MessageSource.rank)
        tickets = await self._all(Ticket, cid, Ticket.number)
        notes = await self._all(TicketNote, cid, TicketNote.created_at)

        sources_by: dict[uuid.UUID, list[dict[str, Any]]] = {}
        for s in sources:
            sources_by.setdefault(s.message_id, []).append(
                _row(s, ("rank", "score", "title", "page", "snippet"))
            )
        messages_by: dict[uuid.UUID, list[dict[str, Any]]] = {}
        for m in messages:
            entry = _row(m, ("id", "sender", "sender_user_id", "content", "created_at"))
            entry["handover_reason"] = m.handover_reason
            entry["sources"] = sources_by.get(m.id, [])
            messages_by.setdefault(m.conversation_id, []).append(entry)
        notes_by: dict[uuid.UUID, list[dict[str, Any]]] = {}
        for n in notes:
            notes_by.setdefault(n.ticket_id, []).append(
                _row(n, ("author_id", "content", "created_at"))
            )
        tickets_by = {
            t.conversation_id: {
                **_row(
                    t,
                    (
                        "number",
                        "status",
                        "subject",
                        "reason",
                        "assignee_id",
                        "created_at",
                        "resolved_at",
                    ),
                ),
                "notes": notes_by.get(t.id, []),
            }
            for t in tickets
        }
        return [
            {
                **_row(
                    c,
                    (
                        "id",
                        "channel_id",
                        "status",
                        "locale",
                        "started_at",
                        "last_message_at",
                        "closed_at",
                    ),
                ),
                "ticket": tickets_by.get(c.id),
                "messages": messages_by.get(c.id, []),
            }
            for c in conversations
        ]


def export_filename(company: Company) -> str:
    return f"supportpilot-export-{company.slug}-{datetime.now(UTC):%Y%m%d}.zip"


async def build_export(
    session: TenantSession, providers: Providers, company: Company
) -> tempfile.SpooledTemporaryFile[bytes]:
    """Writes the archive to a spooled temp file (memory up to 16 MB, then disk)."""
    # Closed by iter_file() once the response has been streamed.
    target: tempfile.SpooledTemporaryFile[bytes] = tempfile.SpooledTemporaryFile(  # noqa: SIM115
        max_size=16 * 1024 * 1024
    )
    await CompanyExporter(session, providers).write(company, target)
    target.seek(0)
    return target


def iter_file(file: IO[bytes], chunk_size: int = 64 * 1024) -> Iterator[bytes]:
    try:
        while chunk := file.read(chunk_size):
            yield chunk
    finally:
        file.close()
