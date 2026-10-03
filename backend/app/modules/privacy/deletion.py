"""Company deletion with a 30-day grace period (ADR 0013).

Requesting deletion deactivates the company immediately (sign-in and widget blocked, sessions
revoked) and schedules the final purge. Until then the platform operator can cancel it; afterwards
the maintenance job deletes the company row - every tenant table cascades - and its files.
"""

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.mail.rendering import EmailTemplate
from app.mail.sender import EmailDispatcher, OutgoingEmail
from app.modules.auth.models import RefreshToken, User, UserRole
from app.modules.tenancy.models import Company, CompanyStatus

GRACE_PERIOD = timedelta(days=30)


async def schedule(
    session: AsyncSession, company: Company, *, now: datetime | None = None
) -> datetime:
    """Deactivates the company and schedules its purge. Idempotent; returns the purge time."""
    now = now or datetime.now(UTC)
    if company.deletion_scheduled_for is None:
        company.deletion_scheduled_for = now + GRACE_PERIOD
    company.status = CompanyStatus.DEACTIVATED
    company.deactivated_at = company.deactivated_at or now
    await session.execute(
        update(RefreshToken)
        .where(RefreshToken.company_id == company.id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=now)
        .execution_options(synchronize_session=False)
    )
    return company.deletion_scheduled_for


async def notify_admins(
    session: AsyncSession, company: Company, *, settings: Settings, dispatcher: EmailDispatcher
) -> None:
    """E-mails all active admins about the scheduled deletion (call after commit)."""
    assert company.deletion_scheduled_for is not None  # noqa: S101 - set by schedule()
    admins = (
        await session.execute(
            select(User.email, User.full_name).where(
                User.company_id == company.id,
                User.role == UserRole.COMPANY_ADMIN,
                User.is_active.is_(True),
            )
        )
    ).all()
    for email, name in admins:
        await dispatcher.dispatch(
            OutgoingEmail(
                to=email,
                template=EmailTemplate.DELETION_SCHEDULED,
                locale=company.default_locale.value,
                context={
                    "name": name,
                    "company_name": company.name,
                    "date": f"{company.deletion_scheduled_for:%d.%m.%Y}",
                    "support_email": settings.support_email,
                },
            )
        )


def cancel(company: Company) -> None:
    """Cancels a scheduled deletion and reactivates the company."""
    company.deletion_scheduled_for = None
    company.status = CompanyStatus.ACTIVE
    company.deactivated_at = None


async def due_companies(session: AsyncSession, now: datetime) -> list[uuid.UUID]:
    return list(
        (
            await session.execute(
                select(Company.id).where(
                    Company.deletion_scheduled_for.is_not(None),
                    Company.deletion_scheduled_for <= now,
                )
            )
        ).scalars()
    )
