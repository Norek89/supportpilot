"""Knowledge base: documents, FAQ items, chunks with embeddings (pgvector) and company AI settings.

Revision ID: 0003
Revises: 0002
Create Date: 2026-09-30

All three new tables are tenant tables: company_id NOT NULL, Row-Level Security enabled and
forced, same ``tenant_isolation`` policy as in 0002.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import Vector

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

NEW_TENANT_TABLES = ("documents", "faq_items", "chunks")
INDEX_STATUS = sa.Enum(
    "pending",
    "processing",
    "ready",
    "failed",
    name="index_status",
    native_enum=False,
    create_constraint=False,
    length=32,
)
STATUS_CHECK = "status IN ('pending', 'processing', 'ready', 'failed')"


def _timestamps() -> list[sa.Column[object]]:
    return [
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
    ]


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    op.create_table(
        "faq_items",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("company_id", sa.Uuid(), nullable=False),
        sa.Column("question", sa.String(length=500), nullable=False),
        sa.Column("answer", sa.Text(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("status", INDEX_STATUS, nullable=False),
        sa.Column("indexed_at", sa.DateTime(timezone=True), nullable=True),
        *_timestamps(),
        sa.CheckConstraint(STATUS_CHECK, name=op.f("ck_faq_items_index_status")),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], name=op.f("fk_faq_items_company_id_companies"), ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_faq_items")),
    )
    op.create_index(op.f("ix_faq_items_company_id"), "faq_items", ["company_id"])

    op.create_table(
        "documents",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("company_id", sa.Uuid(), nullable=False),
        sa.Column("title", sa.String(length=300), nullable=False),
        sa.Column("doc_type", sa.Enum("pdf", "text", name="document_type", native_enum=False, create_constraint=False, length=32), nullable=False),
        sa.Column("original_filename", sa.String(length=255), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("sha256", sa.String(length=64), nullable=False),
        sa.Column("storage_key", sa.String(length=80), nullable=False),
        sa.Column("status", INDEX_STATUS, nullable=False),
        sa.Column("error_code", sa.String(length=64), nullable=True),
        sa.Column("page_count", sa.Integer(), nullable=True),
        sa.Column("chunk_count", sa.Integer(), nullable=False),
        sa.Column("uploaded_by_id", sa.Uuid(), nullable=True),
        sa.Column("indexed_at", sa.DateTime(timezone=True), nullable=True),
        *_timestamps(),
        sa.CheckConstraint("doc_type IN ('pdf', 'text')", name=op.f("ck_documents_document_type")),
        sa.CheckConstraint(STATUS_CHECK, name=op.f("ck_documents_index_status")),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], name=op.f("fk_documents_company_id_companies"), ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["uploaded_by_id"], ["users.id"], name=op.f("fk_documents_uploaded_by_id_users"), ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_documents")),
        sa.UniqueConstraint("company_id", "sha256", name=op.f("uq_documents_company_id_sha256")),
    )
    op.create_index(op.f("ix_documents_company_id"), "documents", ["company_id"])

    op.create_table(
        "chunks",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("company_id", sa.Uuid(), nullable=False),
        sa.Column("document_id", sa.Uuid(), nullable=True),
        sa.Column("faq_item_id", sa.Uuid(), nullable=True),
        sa.Column("ordinal", sa.Integer(), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("page", sa.Integer(), nullable=True),
        sa.Column("token_count", sa.Integer(), nullable=False),
        sa.Column("embedding", Vector(dim=1024), nullable=False),
        sa.Column("embedding_model", sa.String(length=100), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("(document_id IS NULL) <> (faq_item_id IS NULL)", name=op.f("ck_chunks_exactly_one_source")),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], name=op.f("fk_chunks_company_id_companies"), ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["document_id"], ["documents.id"], name=op.f("fk_chunks_document_id_documents"), ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["faq_item_id"], ["faq_items.id"], name=op.f("fk_chunks_faq_item_id_faq_items"), ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_chunks")),
    )
    op.create_index(op.f("ix_chunks_company_id"), "chunks", ["company_id"])
    op.create_index(op.f("ix_chunks_company_id_document_id"), "chunks", ["company_id", "document_id"])
    op.create_index(op.f("ix_chunks_faq_item_id"), "chunks", ["faq_item_id"])
    op.create_index(
        "ix_chunks_embedding_hnsw",
        "chunks",
        ["embedding"],
        postgresql_using="hnsw",
        postgresql_ops={"embedding": "vector_cosine_ops"},
    )

    op.add_column("companies", sa.Column("retrieval_threshold", sa.Double(), nullable=True))
    op.add_column("companies", sa.Column("llm_model", sa.String(length=64), nullable=True))
    op.add_column("companies", sa.Column("encrypted_data_key", sa.LargeBinary(), nullable=True))

    for table in NEW_TENANT_TABLES:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY tenant_isolation ON {table} "
            "USING (company_id = app_current_company_id()) "
            "WITH CHECK (company_id = app_current_company_id())"
        )
        op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {table} TO app_user, app_platform")


def downgrade() -> None:
    op.drop_column("companies", "encrypted_data_key")
    op.drop_column("companies", "llm_model")
    op.drop_column("companies", "retrieval_threshold")
    op.drop_table("chunks")
    op.drop_table("documents")
    op.drop_table("faq_items")
    # The vector extension stays installed; other databases/objects may use it.
