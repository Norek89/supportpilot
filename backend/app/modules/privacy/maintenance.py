"""Daily maintenance: retention deletion, expired tokens, scheduled company purges.

Runs on the ``app_platform`` connection (it spans all companies). Logs only counts and ids.
"""

from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, text

from app.core.logging import get_logger
from app.db import Database
from app.modules.audit import service as audit
from app.modules.auth.models import PlatformRefreshToken, RefreshToken, UserToken
from app.modules.privacy import deletion
from app.modules.tenancy.models import Company
from app.providers.storage import StorageBackend

log = get_logger(__name__)

# Conversations with no activity for longer than the company's retention period. Cascades to
# messages, sources, tickets, notes and knowledge gaps.
_PURGE_CONVERSATIONS_SQL = text("""
DELETE FROM conversations c
USING companies co
WHERE c.company_id = co.id
  AND c.last_message_at < CAST(:now AS timestamptz) - make_interval(days => co.retention_days)
""")

# Expired tokens are useless but still personal data (linked to users).
TOKEN_GRACE = timedelta(days=1)


@dataclass
class MaintenanceReport:
    conversations_deleted: int = 0
    tokens_deleted: int = 0
    companies_purged: list[str] = field(default_factory=list)


async def purge_expired_conversations(database: Database, now: datetime) -> int:
    async with database.platform_session() as session:
        result = await session.execute(_PURGE_CONVERSATIONS_SQL, {"now": now})
        await session.commit()
        return int(getattr(result, "rowcount", 0) or 0)


async def purge_expired_tokens(database: Database, now: datetime) -> int:
    cutoff = now - TOKEN_GRACE
    total = 0
    async with database.platform_session() as session:
        for model in (RefreshToken, PlatformRefreshToken, UserToken):
            result = await session.execute(
                delete(model)
                .where(model.expires_at < cutoff)
                .execution_options(synchronize_session=False)
            )
            total += int(getattr(result, "rowcount", 0) or 0)
        await session.commit()
    return total


async def purge_due_companies(
    database: Database, storage: StorageBackend, now: datetime
) -> list[str]:
    purged: list[str] = []
    async with database.platform_session() as session:
        for company_id in await deletion.due_companies(session, now):
            # Files first: if that fails the row (and the schedule) stays and is retried.
            await storage.delete_company(company_id)
            await session.execute(
                delete(Company)
                .where(Company.id == company_id)
                .execution_options(synchronize_session=False)
            )
            audit.record_platform(
                session,
                admin_id=None,
                action="platform.company_purged",
                target_company_id=company_id,
            )
            await session.commit()
            purged.append(str(company_id))
            log.info("company_purged", company_id=str(company_id))
    return purged


async def run_maintenance(
    database: Database, storage: StorageBackend, now: datetime | None = None
) -> MaintenanceReport:
    now = now or datetime.now(UTC)
    report = MaintenanceReport(
        conversations_deleted=await purge_expired_conversations(database, now),
        tokens_deleted=await purge_expired_tokens(database, now),
        companies_purged=await purge_due_companies(database, storage, now),
    )
    log.info(
        "maintenance_finished",
        conversations_deleted=report.conversations_deleted,
        tokens_deleted=report.tokens_deleted,
        companies_purged=len(report.companies_purged),
    )
    return report
