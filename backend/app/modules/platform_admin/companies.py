"""Superadmin view of the tenants: usage figures and (de)activation.

Runs on the ``app_platform`` connection (BYPASSRLS). Only aggregates and admin contact data are
returned - never conversation contents, documents or end-customer data (data minimisation).
"""

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.core.errors import NotFound
from app.mail.sender import EmailDispatcher
from app.modules.audit import service as audit
from app.modules.audit.models import PlatformAuditLog
from app.modules.auth.models import PlatformAdmin, RefreshToken, User, UserRole
from app.modules.billing.plans import PLANS, PlanId
from app.modules.platform_admin.schemas import (
    CompanyAdminContact,
    CompanyDetail,
    CompanyList,
    CompanyUsage,
    PlatformAuditEntry,
    PlatformOverview,
)
from app.modules.privacy import deletion
from app.modules.tenancy.models import Company, CompanyStatus

_USAGE_SELECT = """
SELECT c.id, c.name, c.slug, c.status, c.created_at, c.deactivated_at, c.deletion_scheduled_for,
       s.plan, s.status AS subscription_status, s.trial_ends_at,
       u.active_users, v.conversations_30d, v.last_activity_at,
       m.bot_answers_30d, m.tokens_30d, d.documents, d.storage_bytes
FROM companies c
LEFT JOIN subscriptions s ON s.company_id = c.id
CROSS JOIN LATERAL (
    SELECT count(*) AS active_users FROM users WHERE company_id = c.id AND is_active
) u
CROSS JOIN LATERAL (
    SELECT count(*) FILTER (WHERE started_at >= now() - interval '30 days') AS conversations_30d,
           max(last_message_at) AS last_activity_at
    FROM conversations WHERE company_id = c.id
) v
CROSS JOIN LATERAL (
    SELECT count(*) FILTER (WHERE sender = 'bot') AS bot_answers_30d,
           coalesce(sum(input_tokens + output_tokens), 0) AS tokens_30d
    FROM messages WHERE company_id = c.id AND created_at >= now() - interval '30 days'
) m
CROSS JOIN LATERAL (
    SELECT count(*) AS documents, coalesce(sum(size_bytes), 0) AS storage_bytes
    FROM documents WHERE company_id = c.id
) d
"""

_FILTER = """
WHERE (CAST(:status AS text) IS NULL OR c.status = :status)
  AND (CAST(:pattern AS text) IS NULL OR c.name ILIKE :pattern ESCAPE '\\'
       OR c.slug ILIKE :pattern ESCAPE '\\')
"""

_LIST_SQL = text(_USAGE_SELECT + _FILTER + "ORDER BY c.created_at DESC LIMIT :limit OFFSET :offset")
_COUNT_SQL = text("SELECT count(*) FROM companies c" + _FILTER)  # noqa: S608 - constants only
_ONE_SQL = text(_USAGE_SELECT + "WHERE c.id = :company_id")

# Paying subscriptions per plan (estimated monthly recurring revenue from the plan prices).
_PAYING_SQL = text(
    "SELECT plan, count(*) FROM subscriptions WHERE status IN ('active', 'past_due') GROUP BY plan"
)

_OVERVIEW_SQL = text("""
SELECT
    (SELECT count(*) FROM companies) AS companies,
    (SELECT count(*) FROM companies WHERE status = 'active') AS active_companies,
    (SELECT count(*) FROM conversations
      WHERE started_at >= now() - interval '30 days') AS conversations_30d,
    (SELECT count(*) FROM messages
      WHERE sender = 'bot' AND created_at >= now() - interval '30 days') AS bot_answers_30d,
    (SELECT coalesce(sum(input_tokens + output_tokens), 0) FROM messages
      WHERE created_at >= now() - interval '30 days') AS tokens_30d,
    (SELECT coalesce(sum(size_bytes), 0) FROM documents) AS storage_bytes
""")


def _like_pattern(query: str | None) -> str | None:
    query = (query or "").strip()
    if not query:
        return None
    escaped = query.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def _usage(row: Any) -> CompanyUsage:
    return CompanyUsage(
        id=row.id,
        name=row.name,
        slug=row.slug,
        status=row.status,
        created_at=row.created_at,
        deactivated_at=row.deactivated_at,
        deletion_scheduled_for=row.deletion_scheduled_for,
        active_users=row.active_users,
        conversations_30d=row.conversations_30d,
        bot_answers_30d=row.bot_answers_30d,
        tokens_30d=int(row.tokens_30d),
        documents=row.documents,
        storage_bytes=int(row.storage_bytes),
        last_activity_at=row.last_activity_at,
        plan=row.plan,
        subscription_status=row.subscription_status,
        trial_ends_at=row.trial_ends_at,
    )


class CompanyAdminService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def overview(self) -> PlatformOverview:
        row = (await self.session.execute(_OVERVIEW_SQL)).one()
        paying = await self.session.execute(_PAYING_SQL)
        mrr = sum(PLANS[PlanId(plan)].monthly_price_cents * count for plan, count in paying)
        return PlatformOverview(
            companies=row.companies,
            active_companies=row.active_companies,
            conversations_30d=row.conversations_30d,
            bot_answers_30d=row.bot_answers_30d,
            tokens_30d=int(row.tokens_30d),
            storage_bytes=int(row.storage_bytes),
            mrr_cents=mrr,
        )

    async def list(
        self, *, query: str | None, status: CompanyStatus | None, limit: int, offset: int
    ) -> CompanyList:
        params: dict[str, Any] = {
            "status": status.value if status else None,
            "pattern": _like_pattern(query),
        }
        rows = await self.session.execute(_LIST_SQL, {**params, "limit": limit, "offset": offset})
        total = await self.session.scalar(_COUNT_SQL, params)
        return CompanyList(items=[_usage(r) for r in rows], total=int(total or 0))

    async def usage(self, company_id: uuid.UUID) -> CompanyUsage:
        row = (await self.session.execute(_ONE_SQL, {"company_id": company_id})).one_or_none()
        if row is None:
            raise NotFound()
        return _usage(row)

    async def detail(self, company_id: uuid.UUID) -> CompanyDetail:
        company = await self.usage(company_id)
        admins = await self.session.execute(
            select(User.full_name, User.email, User.last_login_at)
            .where(
                User.company_id == company_id,
                User.role == UserRole.COMPANY_ADMIN,
                User.is_active.is_(True),
            )
            .order_by(User.created_at)
        )
        entries = await self.session.execute(
            select(PlatformAuditLog.action, PlatformAuditLog.created_at)
            .where(PlatformAuditLog.target_company_id == company_id)
            .order_by(PlatformAuditLog.created_at.desc())
            .limit(20)
        )
        return CompanyDetail(
            company=company,
            admins=[
                CompanyAdminContact(name=name, email=email, last_login_at=last_login)
                for name, email, last_login in admins
            ],
            audit=[PlatformAuditEntry(action=a, created_at=at) for a, at in entries],
        )

    async def set_active(
        self, admin: PlatformAdmin, company_id: uuid.UUID, *, active: bool
    ) -> CompanyUsage:
        company = (
            await self.session.execute(
                select(Company).where(Company.id == company_id).with_for_update()
            )
        ).scalar_one_or_none()
        if company is None:
            raise NotFound()
        if active and company.deletion_scheduled_for is not None:
            # Reactivating is the way to cancel a scheduled deletion during the grace period.
            deletion.cancel(company)
            audit.record_platform(
                self.session,
                admin_id=admin.id,
                action="platform.company_deletion_cancelled",
                target_company_id=company_id,
            )
            audit.record_platform(
                self.session,
                admin_id=admin.id,
                action="platform.company_activated",
                target_company_id=company_id,
            )
            await self.session.commit()
            return await self.usage(company_id)
        target = CompanyStatus.ACTIVE if active else CompanyStatus.DEACTIVATED
        if company.status != target:
            company.status = target
            company.deactivated_at = None if active else datetime.now(UTC)
            if not active:
                # Access tokens are re-checked on every request; refresh tokens are revoked so
                # no session can be extended after a later reactivation either.
                await self.session.execute(
                    update(RefreshToken)
                    .where(RefreshToken.company_id == company_id, RefreshToken.revoked_at.is_(None))
                    .values(revoked_at=datetime.now(UTC))
                )
            audit.record_platform(
                self.session,
                admin_id=admin.id,
                action="platform.company_activated" if active else "platform.company_deactivated",
                target_company_id=company_id,
            )
            await self.session.commit()
        else:
            await self.session.rollback()  # release the row lock
        return await self.usage(company_id)

    async def schedule_deletion(
        self,
        admin: PlatformAdmin,
        company_id: uuid.UUID,
        *,
        settings: Settings,
        dispatcher: EmailDispatcher,
    ) -> CompanyUsage:
        """E.g. on a customer's written request; same 30-day grace period as self-service."""
        company = (
            await self.session.execute(
                select(Company).where(Company.id == company_id).with_for_update()
            )
        ).scalar_one_or_none()
        if company is None:
            raise NotFound()
        already = company.deletion_scheduled_for is not None
        await deletion.schedule(self.session, company)
        if not already:
            audit.record_platform(
                self.session,
                admin_id=admin.id,
                action="platform.company_deletion_scheduled",
                target_company_id=company_id,
            )
        await self.session.commit()
        if not already:
            await deletion.notify_admins(
                self.session, company, settings=settings, dispatcher=dispatcher
            )
        return await self.usage(company_id)
