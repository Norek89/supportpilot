from datetime import datetime
from enum import StrEnum

from sqlalchemy import String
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

    name: Mapped[str] = mapped_column(String(200))
    slug: Mapped[str] = mapped_column(String(80), unique=True)
    status: Mapped[CompanyStatus] = mapped_column(
        str_enum(CompanyStatus, "company_status"), default=CompanyStatus.ACTIVE
    )
    default_locale: Mapped[Locale] = mapped_column(str_enum(Locale, "locale"), default=Locale.DE)
    retention_days: Mapped[int] = mapped_column(default=180)
    deactivated_at: Mapped[datetime | None]

    @property
    def is_active(self) -> bool:
        return self.status == CompanyStatus.ACTIVE
