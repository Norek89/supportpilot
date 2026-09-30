import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.modules.knowledge.models import DocumentType, IndexStatus
from app.modules.rag.service import AnswerStatus, HandoverReason

Question = Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=500)]
Answer = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=5000)]


class DocumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    doc_type: DocumentType
    original_filename: str
    size_bytes: int
    status: IndexStatus
    error_code: str | None
    page_count: int | None
    chunk_count: int
    created_at: datetime
    indexed_at: datetime | None


class DocumentList(BaseModel):
    items: list[DocumentOut]


class FaqCreate(BaseModel):
    question: Question
    answer: Answer
    is_active: bool = True


class FaqUpdate(BaseModel):
    question: Question | None = None
    answer: Answer | None = None
    is_active: bool | None = None


class FaqOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    question: str
    answer: str
    is_active: bool
    status: IndexStatus
    updated_at: datetime


class FaqList(BaseModel):
    items: list[FaqOut]


class TestQuery(BaseModel):
    question: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)
    ]


class SourceOut(BaseModel):
    title: str
    page: int | None
    score: float
    snippet: str
    document_id: uuid.UUID | None
    faq_item_id: uuid.UUID | None


class AnswerOut(BaseModel):
    status: AnswerStatus
    answer: str | None
    reason: HandoverReason | None
    top_score: float | None
    threshold: float
    model: str | None
    sources: list[SourceOut]


class AISettingsOut(BaseModel):
    retrieval_threshold: float
    retrieval_threshold_override: float | None
    default_retrieval_threshold: float
    llm_model: str
    llm_model_override: str | None
    allowed_llm_models: list[str]


class AISettingsUpdate(BaseModel):
    """Omitted fields stay unchanged; ``null`` resets to the platform default."""

    retrieval_threshold: float | None = Field(default=None, ge=0.2, le=0.95)
    llm_model: Literal["claude-haiku-4-5", "claude-sonnet-5-5"] | None = None
