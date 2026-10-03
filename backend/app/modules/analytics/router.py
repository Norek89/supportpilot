import uuid

from fastapi import APIRouter, Depends, Query

from app.db import TenantSession, get_session
from app.modules.analytics.schemas import DashboardStats, GapList, GapResolved
from app.modules.analytics.service import DashboardService
from app.modules.audit import service as audit
from app.modules.auth.deps import CurrentUser, require_company_admin, require_staff

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get("/stats", response_model=DashboardStats)
async def stats(
    days: int = Query(default=30, ge=1, le=90),
    current: CurrentUser = Depends(require_staff),
    session: TenantSession = Depends(get_session),
) -> DashboardStats:
    return await DashboardService(session).stats(current.company.id, days)


@router.get("/knowledge-gaps", response_model=GapList)
async def knowledge_gaps(
    limit: int = Query(default=50, ge=1, le=200),
    current: CurrentUser = Depends(require_staff),
    session: TenantSession = Depends(get_session),
) -> GapList:
    """Open questions the assistant could not answer, grouped by wording, most frequent first."""
    return await DashboardService(session).gaps(current.company.id, limit)


@router.post("/knowledge-gaps/{gap_id}/resolve", response_model=GapResolved)
async def resolve_gap(
    gap_id: uuid.UUID,
    current: CurrentUser = Depends(require_company_admin),
    session: TenantSession = Depends(get_session),
) -> GapResolved:
    resolved = await DashboardService(session).resolve_gap(current.company.id, gap_id)
    audit.record(
        session,
        company_id=current.company.id,
        actor_user_id=current.user.id,
        action="knowledge_gap.resolved",
        entity_type="knowledge_gap",
        entity_id=gap_id,
        meta={"count": resolved},
    )
    await session.commit()
    return GapResolved(resolved=resolved)
