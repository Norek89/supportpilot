import uuid
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.audit.models import AuditLog, PlatformAuditLog


def record(
    session: AsyncSession,
    *,
    company_id: uuid.UUID,
    actor_user_id: uuid.UUID | None,
    action: str,
    entity_type: str | None = None,
    entity_id: uuid.UUID | None = None,
    meta: dict[str, Any] | None = None,
) -> None:
    """Add an audit entry to the current unit of work. ``meta`` must not contain personal data."""
    session.add(
        AuditLog(
            company_id=company_id,
            actor_user_id=actor_user_id,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            meta=meta or {},
        )
    )


def record_platform(
    session: AsyncSession,
    *,
    admin_id: uuid.UUID | None,
    action: str,
    target_company_id: uuid.UUID | None = None,
    meta: dict[str, Any] | None = None,
) -> None:
    session.add(
        PlatformAuditLog(
            admin_id=admin_id, action=action, target_company_id=target_company_id, meta=meta or {}
        )
    )
