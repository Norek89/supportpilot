from datetime import datetime
from enum import StrEnum

from sqlalchemy import CheckConstraint, LargeBinary, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.types import str_enum
from app.db import Base, TimestampMixin, UUIDPrimaryKeyMixin


class CompanyStatus(StrEnum):
    ACTIVE = "active"
    DEACTIVATED = "deactivated"


class Locale(StrEnum):
    DE = "de"
    EN = "en"


class Company(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A tenant. Platform-level table (not itself tenant-scoped)."""

    __tablename__ = "companies"
    __table_args__ = (
        CheckConstraint("retention_days BETWEEN 30 AND 3650", name="retention_days_range"),
    )

    name: Mapped[str] = mapped_column(String(200))
    slug: Mapped[str] = mapped_column(String(80), unique=True)
    status: Mapped[CompanyStatus] = mapped_column(
        str_enum(CompanyStatus, "company_status"), default=CompanyStatus.ACTIVE
    )
    default_locale: Mapped[Locale] = mapped_column(str_enum(Locale, "locale"), default=Locale.DE)
    # Conversations without activity for this many days are deleted (GDPR data minimisation).
    retention_days: Mapped[int] = mapped_column(default=180)
    deactivated_at: Mapped[datetime | None]
    # Set when deletion was requested: the company is deactivated and purged at this time.
    deletion_scheduled_for: Mapped[datetime | None]
    # NULL = platform default (settings.retrieval_threshold / settings.llm_model).
    retrieval_threshold: Mapped[float | None]
    llm_model: Mapped[str | None] = mapped_column(String(64))
    # Company data key, wrapped with the master key (ADR 0008). Created on first upload.
    encrypted_data_key: Mapped[bytes | None] = mapped_column(LargeBinary)
    # Source of per-company ticket numbers (incremented atomically).
    ticket_counter: Mapped[int] = mapped_column(default=0, server_default="0")

    @property
    def is_active(self) -> bool:
        return self.status == CompanyStatus.ACTIVE
