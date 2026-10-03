import uuid
from datetime import datetime

from pydantic import BaseModel

from app.modules.tenancy.models import CompanyStatus


class CompanyUsage(BaseModel):
    """Usage figures only: the platform admin never sees conversation contents."""

    id: uuid.UUID
    name: str
    slug: str
    status: CompanyStatus
    created_at: datetime
    deactivated_at: datetime | None
    deletion_scheduled_for: datetime | None
    active_users: int
    conversations_30d: int
    bot_answers_30d: int
    tokens_30d: int
    documents: int
    storage_bytes: int
    last_activity_at: datetime | None
    plan: str | None
    subscription_status: str | None
    trial_ends_at: datetime | None


class CompanyList(BaseModel):
    items: list[CompanyUsage]
    total: int


class CompanyAdminContact(BaseModel):
    name: str | None
    email: str
    last_login_at: datetime | None


class PlatformAuditEntry(BaseModel):
    action: str
    created_at: datetime


class CompanyDetail(BaseModel):
    company: CompanyUsage
    admins: list[CompanyAdminContact]
    audit: list[PlatformAuditEntry]


class PlatformOverview(BaseModel):
    companies: int
    active_companies: int
    conversations_30d: int
    bot_answers_30d: int
    tokens_30d: int
    storage_bytes: int
    mrr_cents: int = 0
