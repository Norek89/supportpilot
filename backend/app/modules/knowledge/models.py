import uuid
from datetime import datetime
from enum import StrEnum

from pgvector.sqlalchemy import Vector
from sqlalchemy import CheckConstraint, ForeignKey, Index, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.types import str_enum
from app.db import Base, TenantMixin, TimestampMixin, UUIDPrimaryKeyMixin
from app.providers.embeddings import EMBEDDING_DIMENSIONS


class DocumentType(StrEnum):
    PDF = "pdf"
    TEXT = "text"


class IndexStatus(StrEnum):
    PENDING = "pending"
    PROCESSING = "processing"
    READY = "ready"
    FAILED = "failed"


class Document(UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin, Base):
    """An uploaded knowledge file. The file itself is stored encrypted (ADR 0008)."""

    __tablename__ = "documents"
    __table_args__ = (UniqueConstraint("company_id", "sha256"),)

    title: Mapped[str] = mapped_column(String(300))
    doc_type: Mapped[DocumentType] = mapped_column(str_enum(DocumentType, "document_type"))
    original_filename: Mapped[str] = mapped_column(String(255))
    size_bytes: Mapped[int]
    sha256: Mapped[str] = mapped_column(String(64))
    storage_key: Mapped[str] = mapped_column(String(80))
    status: Mapped[IndexStatus] = mapped_column(
        str_enum(IndexStatus, "index_status"), default=IndexStatus.PENDING
    )
    error_code: Mapped[str | None] = mapped_column(String(64))
    page_count: Mapped[int | None]
    chunk_count: Mapped[int] = mapped_column(default=0)
    uploaded_by_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    indexed_at: Mapped[datetime | None]


class FaqItem(UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin, Base):
    __tablename__ = "faq_items"

    question: Mapped[str] = mapped_column(String(500))
    answer: Mapped[str] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(default=True)
    status: Mapped[IndexStatus] = mapped_column(
        str_enum(IndexStatus, "index_status"), default=IndexStatus.PENDING
    )
    indexed_at: Mapped[datetime | None]


class Chunk(UUIDPrimaryKeyMixin, TenantMixin, Base):
    """A searchable passage of a document or FAQ item, with its embedding."""

    __tablename__ = "chunks"
    __table_args__ = (
        CheckConstraint(
            "(document_id IS NULL) <> (faq_item_id IS NULL)", name="exactly_one_source"
        ),
        Index(None, "company_id", "document_id"),
        Index(
            "ix_chunks_embedding_hnsw",
            "embedding",
            postgresql_using="hnsw",
            postgresql_ops={"embedding": "vector_cosine_ops"},
        ),
    )

    document_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE")
    )
    faq_item_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("faq_items.id", ondelete="CASCADE"), index=True
    )
    ordinal: Mapped[int]
    content: Mapped[str] = mapped_column(Text)
    page: Mapped[int | None]
    token_count: Mapped[int]
    embedding: Mapped[list[float]] = mapped_column(Vector(EMBEDDING_DIMENSIONS))
    embedding_model: Mapped[str] = mapped_column(String(100))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
