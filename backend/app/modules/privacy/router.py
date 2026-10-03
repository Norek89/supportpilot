"""Company-level privacy functions for company admins: retention, export, deletion."""

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Response, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field, StringConstraints

from app.config import Settings, get_settings
from app.core.cookies import clear_session_cookies
from app.core.errors import AppError
from app.core.rate_limit import get_rate_limiter
from app.core.security import verify_password
from app.db import TenantSession, get_session
from app.mail.sender import EmailDispatcher, get_dispatcher
from app.modules.audit import service as audit
from app.modules.auth.deps import CurrentUser, require_company_admin
from app.modules.privacy import deletion
from app.modules.privacy.export import build_export, export_filename, iter_file
from app.providers.registry import Providers, get_providers

router = APIRouter(prefix="/company", tags=["company"])


class CompanySettingsOut(BaseModel):
    retention_days: int
    deletion_scheduled_for: datetime | None


class CompanySettingsUpdate(BaseModel):
    retention_days: int = Field(ge=30, le=3650)


class DeletionRequest(BaseModel):
    # Typing the company name and the own password guards against accidents and stolen sessions.
    company_name: Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)]
    password: Annotated[str, StringConstraints(max_length=200)]


class DeletionScheduled(BaseModel):
    deletion_scheduled_for: datetime


class ConfirmationMismatch(AppError):
    code = "confirmation_mismatch"
    message = "The company name does not match"


class InvalidPassword(AppError):
    code = "invalid_current_password"
    message = "The password is wrong"


def _settings_out(current: CurrentUser) -> CompanySettingsOut:
    return CompanySettingsOut(
        retention_days=current.company.retention_days,
        deletion_scheduled_for=current.company.deletion_scheduled_for,
    )


@router.get("/settings", response_model=CompanySettingsOut)
async def get_company_settings(
    current: CurrentUser = Depends(require_company_admin),
) -> CompanySettingsOut:
    return _settings_out(current)


@router.patch("/settings", response_model=CompanySettingsOut)
async def update_company_settings(
    data: CompanySettingsUpdate,
    current: CurrentUser = Depends(require_company_admin),
    session: TenantSession = Depends(get_session),
) -> CompanySettingsOut:
    if data.retention_days != current.company.retention_days:
        audit.record(
            session,
            company_id=current.company.id,
            actor_user_id=current.user.id,
            action="company.retention_changed",
            entity_type="company",
            entity_id=current.company.id,
            meta={"from": current.company.retention_days, "to": data.retention_days},
        )
        current.company.retention_days = data.retention_days
        await session.commit()
    return _settings_out(current)


@router.get("/export")
async def export_company_data(
    current: CurrentUser = Depends(require_company_admin),
    session: TenantSession = Depends(get_session),
    providers: Providers = Depends(get_providers),
) -> StreamingResponse:
    """All data of the company as a ZIP archive (GDPR Art. 20)."""
    await get_rate_limiter().check(
        "company_export", str(current.company.id), limit=5, window_seconds=3600
    )
    archive = await build_export(session, providers, current.company)
    audit.record(
        session,
        company_id=current.company.id,
        actor_user_id=current.user.id,
        action="company.exported",
        entity_type="company",
        entity_id=current.company.id,
    )
    await session.commit()
    return StreamingResponse(
        iter_file(archive),
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="{export_filename(current.company)}"',
            "Cache-Control": "no-store",
        },
    )


@router.post("/deletion", response_model=DeletionScheduled, status_code=status.HTTP_202_ACCEPTED)
async def request_deletion(
    data: DeletionRequest,
    response: Response,
    current: CurrentUser = Depends(require_company_admin),
    session: TenantSession = Depends(get_session),
    settings: Settings = Depends(get_settings),
    dispatcher: EmailDispatcher = Depends(get_dispatcher),
) -> DeletionScheduled:
    """Schedules the deletion of the whole company (30-day grace period) and signs out."""
    await get_rate_limiter().check(
        "company_deletion", str(current.user.id), limit=5, window_seconds=900
    )
    if data.company_name != current.company.name.strip():
        raise ConfirmationMismatch()
    if not verify_password(current.user.password_hash, data.password):
        raise InvalidPassword()
    scheduled_for = await deletion.schedule(session, current.company)
    audit.record(
        session,
        company_id=current.company.id,
        actor_user_id=current.user.id,
        action="company.deletion_requested",
        entity_type="company",
        entity_id=current.company.id,
    )
    await session.commit()
    await deletion.notify_admins(session, current.company, settings=settings, dispatcher=dispatcher)
    clear_session_cookies(response, settings)
    return DeletionScheduled(deletion_scheduled_for=scheduled_for)
