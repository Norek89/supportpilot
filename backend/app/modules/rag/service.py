"""Retrieval-augmented answers.

Decision rule (spec): if the best retrieval score is below the company's threshold, no answer is
generated and the conversation goes to a human. The model's self-assessment is never used as a
confidence score; it may only *decline* (NO_ANSWER / refusal), which also hands over.
"""

import uuid
from dataclasses import dataclass, field
from enum import StrEnum

from sqlalchemy import and_, or_, select, text

from app.config import Settings
from app.core.logging import get_logger
from app.db import TenantSession
from app.modules.knowledge.models import Chunk, Document, FaqItem, IndexStatus
from app.modules.rag.prompt import ContextPassage, is_no_answer, system_prompt, user_prompt
from app.modules.tenancy.models import Company
from app.providers.embeddings import EmbeddingError
from app.providers.llm import LLMRequest, LLMUnavailable
from app.providers.registry import Providers

log = get_logger(__name__)


class AnswerStatus(StrEnum):
    ANSWERED = "answered"
    HANDOVER = "handover"


class HandoverReason(StrEnum):
    NO_KNOWLEDGE = "no_knowledge"  # nothing indexed / nothing found
    LOW_SCORE = "low_score"  # best match below threshold, LLM not called
    MODEL_DECLINED = "model_declined"  # model said the context is insufficient
    MODEL_REFUSED = "model_refused"  # safety refusal
    SERVICE_UNAVAILABLE = "service_unavailable"  # embedding/LLM outage


@dataclass(frozen=True, slots=True)
class RetrievedChunk:
    chunk_id: uuid.UUID
    document_id: uuid.UUID | None
    faq_item_id: uuid.UUID | None
    title: str
    page: int | None
    content: str
    score: float


@dataclass(frozen=True, slots=True)
class AnswerResult:
    status: AnswerStatus
    answer: str | None
    reason: HandoverReason | None
    top_score: float | None
    threshold: float
    # Passages actually given to the model, in prompt order (traceability).
    sources: list[RetrievedChunk] = field(default_factory=list)
    model: str | None = None
    input_tokens: int = 0
    output_tokens: int = 0


async def retrieve(
    session: TenantSession,
    company_id: uuid.UUID,
    query_vector: list[float],
    *,
    top_k: int,
) -> list[RetrievedChunk]:
    """Nearest chunks of *this* company. The company filter is part of the same statement,
    so other tenants' rows never reach scoring (RLS applies on top)."""
    # Larger candidate list for the HNSW index so the company filter cannot starve results.
    await session.execute(text("SET LOCAL hnsw.ef_search = 100"))
    distance = Chunk.embedding.cosine_distance(query_vector)
    rows = await session.execute(
        select(Chunk, Document.title, FaqItem.question, (1 - distance).label("score"))
        .outerjoin(Document, Document.id == Chunk.document_id)
        .outerjoin(FaqItem, FaqItem.id == Chunk.faq_item_id)
        .where(
            Chunk.company_id == company_id,
            or_(
                Chunk.document_id.is_not(None),
                and_(FaqItem.is_active.is_(True), FaqItem.status == IndexStatus.READY),
            ),
        )
        .order_by(distance)
        .limit(top_k)
    )
    return [
        RetrievedChunk(
            chunk_id=chunk.id,
            document_id=chunk.document_id,
            faq_item_id=chunk.faq_item_id,
            title=doc_title or (f"FAQ: {faq_question}" if faq_question else "Quelle"),
            page=chunk.page,
            content=chunk.content,
            score=float(score),
        )
        for chunk, doc_title, faq_question, score in rows
    ]


class RagService:
    def __init__(self, session: TenantSession, providers: Providers, settings: Settings) -> None:
        self.session = session
        self.providers = providers
        self.settings = settings

    def threshold_for(self, company: Company) -> float:
        if company.retrieval_threshold is not None:
            return company.retrieval_threshold
        return self.settings.retrieval_threshold

    async def answer(self, company: Company, question: str) -> AnswerResult:
        threshold = self.threshold_for(company)
        question = question.strip()[: self.settings.max_question_chars]

        try:
            [query_vector] = await self.providers.embedder.embed([question])
        except EmbeddingError:
            log.warning("rag_embedding_unavailable", company_id=str(company.id))
            return AnswerResult(
                AnswerStatus.HANDOVER, None, HandoverReason.SERVICE_UNAVAILABLE, None, threshold
            )

        await self.session.set_tenant(company.id)
        candidates = await retrieve(
            self.session, company.id, query_vector, top_k=self.settings.retrieval_top_k
        )
        if not candidates:
            return AnswerResult(
                AnswerStatus.HANDOVER, None, HandoverReason.NO_KNOWLEDGE, None, threshold
            )

        top_score = candidates[0].score
        if top_score < threshold:
            return AnswerResult(
                AnswerStatus.HANDOVER, None, HandoverReason.LOW_SCORE, top_score, threshold
            )

        sources = [c for c in candidates if c.score >= threshold]
        passages = [
            ContextPassage(number=i, title=s.title, text=s.content)
            for i, s in enumerate(sources, start=1)
        ]
        model = company.llm_model or self.settings.llm_model
        try:
            response = await self.providers.llm.complete(
                LLMRequest(
                    model=model,
                    system=system_prompt(company.name),
                    user=user_prompt(question, passages),
                )
            )
        except LLMUnavailable as exc:
            log.warning("rag_llm_unavailable", company_id=str(company.id), kind=exc.kind)
            return AnswerResult(
                AnswerStatus.HANDOVER,
                None,
                HandoverReason.SERVICE_UNAVAILABLE,
                top_score,
                threshold,
                sources,
                model,
            )

        def result(
            status: AnswerStatus, answer: str | None, reason: HandoverReason | None
        ) -> AnswerResult:
            return AnswerResult(
                status=status,
                answer=answer,
                reason=reason,
                top_score=top_score,
                threshold=threshold,
                sources=sources,
                model=response.model,
                input_tokens=response.input_tokens,
                output_tokens=response.output_tokens,
            )

        if response.refused:
            return result(AnswerStatus.HANDOVER, None, HandoverReason.MODEL_REFUSED)
        if is_no_answer(response.text):
            return result(AnswerStatus.HANDOVER, None, HandoverReason.MODEL_DECLINED)
        return result(AnswerStatus.ANSWERED, response.text.strip(), None)
