import uuid

from fastapi import APIRouter, Depends, File, Form, UploadFile, status

from app.config import ALLOWED_LLM_MODELS, Settings, get_settings
from app.core.rate_limit import get_rate_limiter
from app.db import TenantSession, get_session
from app.modules.audit import service as audit
from app.modules.auth.deps import CurrentUser, require_company_admin, require_staff
from app.modules.knowledge.jobs import KnowledgeJobs, get_jobs
from app.modules.knowledge.schemas import (
    AISettingsOut,
    AISettingsUpdate,
    AnswerOut,
    DocumentList,
    DocumentOut,
    FaqCreate,
    FaqList,
    FaqOut,
    FaqUpdate,
    SourceOut,
    TestQuery,
)
from app.modules.knowledge.service import KnowledgeService
from app.modules.rag.service import AnswerResult, RagService
from app.providers.registry import Providers, get_providers

router = APIRouter(prefix="/knowledge", tags=["knowledge"])


def get_knowledge_service(
    session: TenantSession = Depends(get_session),
    providers: Providers = Depends(get_providers),
    settings: Settings = Depends(get_settings),
    jobs: KnowledgeJobs = Depends(get_jobs),
) -> KnowledgeService:
    return KnowledgeService(session, providers, settings, jobs)


# --- documents -------------------------------------------------------------------------


@router.get("/documents", response_model=DocumentList)
async def list_documents(
    current: CurrentUser = Depends(require_staff),
    service: KnowledgeService = Depends(get_knowledge_service),
) -> DocumentList:
    documents = await service.list_documents(current)
    return DocumentList(items=[DocumentOut.model_validate(d) for d in documents])


@router.post("/documents", response_model=DocumentOut, status_code=status.HTTP_201_CREATED)
async def upload_document(
    file: UploadFile = File(...),
    title: str | None = Form(default=None, max_length=300),
    current: CurrentUser = Depends(require_company_admin),
    service: KnowledgeService = Depends(get_knowledge_service),
) -> DocumentOut:
    await get_rate_limiter().check(
        "document_upload", str(current.company.id), limit=60, window_seconds=3600
    )
    return DocumentOut.model_validate(await service.upload(current, file, title))


@router.get("/documents/{document_id}", response_model=DocumentOut)
async def get_document(
    document_id: uuid.UUID,
    current: CurrentUser = Depends(require_staff),
    service: KnowledgeService = Depends(get_knowledge_service),
) -> DocumentOut:
    return DocumentOut.model_validate(await service.get_document(current, document_id))


@router.post("/documents/{document_id}/reindex", response_model=DocumentOut)
async def reindex_document(
    document_id: uuid.UUID,
    current: CurrentUser = Depends(require_company_admin),
    service: KnowledgeService = Depends(get_knowledge_service),
) -> DocumentOut:
    return DocumentOut.model_validate(await service.reindex(current, document_id))


@router.delete("/documents/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_document(
    document_id: uuid.UUID,
    current: CurrentUser = Depends(require_company_admin),
    service: KnowledgeService = Depends(get_knowledge_service),
) -> None:
    await service.delete_document(current, document_id)


# --- FAQ -------------------------------------------------------------------------------


@router.get("/faq", response_model=FaqList)
async def list_faq(
    current: CurrentUser = Depends(require_staff),
    service: KnowledgeService = Depends(get_knowledge_service),
) -> FaqList:
    return FaqList(items=[FaqOut.model_validate(i) for i in await service.list_faq(current)])


@router.post("/faq", response_model=FaqOut, status_code=status.HTTP_201_CREATED)
async def create_faq(
    data: FaqCreate,
    current: CurrentUser = Depends(require_company_admin),
    service: KnowledgeService = Depends(get_knowledge_service),
) -> FaqOut:
    return FaqOut.model_validate(await service.create_faq(current, data))


@router.patch("/faq/{item_id}", response_model=FaqOut)
async def update_faq(
    item_id: uuid.UUID,
    data: FaqUpdate,
    current: CurrentUser = Depends(require_company_admin),
    service: KnowledgeService = Depends(get_knowledge_service),
) -> FaqOut:
    return FaqOut.model_validate(await service.update_faq(current, item_id, data))


@router.delete("/faq/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_faq(
    item_id: uuid.UUID,
    current: CurrentUser = Depends(require_company_admin),
    service: KnowledgeService = Depends(get_knowledge_service),
) -> None:
    await service.delete_faq(current, item_id)


# --- answer preview ---------------------------------------------------------------------


def answer_out(result: AnswerResult) -> AnswerOut:
    return AnswerOut(
        status=result.status,
        answer=result.answer,
        reason=result.reason,
        top_score=round(result.top_score, 4) if result.top_score is not None else None,
        threshold=result.threshold,
        model=result.model,
        sources=[
            SourceOut(
                title=s.title,
                page=s.page,
                score=round(s.score, 4),
                snippet=s.content[:300],
                document_id=s.document_id,
                faq_item_id=s.faq_item_id,
            )
            for s in result.sources
        ],
    )


@router.post("/test-query", response_model=AnswerOut)
async def preview_answer(
    data: TestQuery,
    current: CurrentUser = Depends(require_staff),
    session: TenantSession = Depends(get_session),
    providers: Providers = Depends(get_providers),
    settings: Settings = Depends(get_settings),
) -> AnswerOut:
    """Lets the team check how the assistant would answer (same pipeline as the widget)."""
    await get_rate_limiter().check("test_query", str(current.user.id), limit=30, window_seconds=60)
    result = await RagService(session, providers, settings).answer(current.company, data.question)
    return answer_out(result)


# --- AI settings ------------------------------------------------------------------------


def ai_settings_out(current: CurrentUser, settings: Settings) -> AISettingsOut:
    company = current.company
    return AISettingsOut(
        retrieval_threshold=company.retrieval_threshold or settings.retrieval_threshold,
        retrieval_threshold_override=company.retrieval_threshold,
        default_retrieval_threshold=settings.retrieval_threshold,
        llm_model=company.llm_model or settings.llm_model,
        llm_model_override=company.llm_model,
        allowed_llm_models=list(ALLOWED_LLM_MODELS),
    )


@router.get("/settings", response_model=AISettingsOut)
async def get_ai_settings(
    current: CurrentUser = Depends(require_staff),
    settings: Settings = Depends(get_settings),
) -> AISettingsOut:
    return ai_settings_out(current, settings)


@router.patch("/settings", response_model=AISettingsOut)
async def update_ai_settings(
    data: AISettingsUpdate,
    current: CurrentUser = Depends(require_company_admin),
    session: TenantSession = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> AISettingsOut:
    changes: dict[str, object] = {}
    if "retrieval_threshold" in data.model_fields_set:
        current.company.retrieval_threshold = data.retrieval_threshold
        changes["retrieval_threshold"] = data.retrieval_threshold
    if "llm_model" in data.model_fields_set:
        current.company.llm_model = data.llm_model
        changes["llm_model"] = data.llm_model
    if changes:
        audit.record(
            session,
            company_id=current.company.id,
            actor_user_id=current.user.id,
            action="ai_settings.updated",
            entity_type="company",
            entity_id=current.company.id,
            meta=changes,
        )
        await session.commit()
    return ai_settings_out(current, settings)
