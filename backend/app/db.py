"""Database engines, sessions and the declarative base.

Two engines exist on purpose:
- ``app`` connects as ``app_user`` (no BYPASSRLS). Every tenant request uses it and
  sets ``app.company_id`` at the start of each transaction.
- ``platform`` connects as ``app_platform`` (BYPASSRLS) and is used only by the
  superadmin area.
"""

import uuid
from collections.abc import AsyncIterator
from datetime import datetime
from typing import Any, ClassVar

from sqlalchemy import DateTime, ForeignKey, MetaData, event, func, text
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, SessionTransaction, mapped_column

from app.config import Settings

NAMING_CONVENTION = {
    "ix": "ix_%(table_name)s_%(column_0_N_name)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}

TENANT_SETTING = "app.company_id"


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)
    type_annotation_map: ClassVar[dict[Any, Any]] = {datetime: DateTime(timezone=True)}


class UUIDPrimaryKeyMixin:
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())


class TenantMixin:
    """Marks a tenant-owned table. ``company_id`` is mandatory and cascades on deletion."""

    company_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("companies.id", ondelete="CASCADE"), index=True
    )


class TenantSession(AsyncSession):
    """Session that re-applies the tenant context at the start of every transaction."""

    async def set_tenant(self, company_id: uuid.UUID | None) -> None:
        self.info["company_id"] = company_id
        if self.in_transaction():
            await self.execute(
                text("SELECT set_config(:key, :value, true)"),
                {"key": TENANT_SETTING, "value": str(company_id) if company_id else ""},
            )


@event.listens_for(Session, "after_begin")
def _apply_tenant_context(
    session: Session, transaction: SessionTransaction, connection: Connection
) -> None:
    # Runs for every transaction; transaction-local, so pooled connections never leak it.
    if not session.info.get("tenant_aware"):
        return
    company_id = session.info.get("company_id")
    connection.execute(
        text("SELECT set_config(:key, :value, true)"),
        {"key": TENANT_SETTING, "value": str(company_id) if company_id else ""},
    )


class Database:
    def __init__(self, settings: Settings) -> None:
        common: dict[str, Any] = {"pool_pre_ping": True, "pool_size": 10, "max_overflow": 10}
        self.app_engine: AsyncEngine = create_async_engine(str(settings.database_url), **common)
        self.platform_engine: AsyncEngine = create_async_engine(
            str(settings.database_platform_url), pool_pre_ping=True, pool_size=3, max_overflow=2
        )
        self._app_sessions = async_sessionmaker(
            self.app_engine, class_=TenantSession, expire_on_commit=False
        )
        self._platform_sessions = async_sessionmaker(
            self.platform_engine, class_=AsyncSession, expire_on_commit=False
        )

    def app_session(self) -> TenantSession:
        session = self._app_sessions()
        # Per-instance info dict; never share tenant state via sessionmaker defaults.
        session.info["tenant_aware"] = True
        session.info["company_id"] = None
        return session

    def platform_session(self) -> AsyncSession:
        return self._platform_sessions()

    async def dispose(self) -> None:
        await self.app_engine.dispose()
        await self.platform_engine.dispose()


_database: Database | None = None


def init_database(settings: Settings) -> Database:
    global _database
    _database = Database(settings)
    return _database


def get_database() -> Database:
    if _database is None:
        raise RuntimeError("Database not initialised")
    return _database


async def get_session() -> AsyncIterator[TenantSession]:
    """Request-scoped session. Callers commit explicitly; anything uncommitted is rolled back."""
    async with get_database().app_session() as session:
        yield session


async def get_platform_session() -> AsyncIterator[AsyncSession]:
    async with get_database().platform_session() as session:
        yield session
