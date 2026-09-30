"""Import every model so ``Base.metadata`` is complete (Alembic, tests)."""

from app.db import Base
from app.modules.audit.models import AuditLog, PlatformAuditLog
from app.modules.auth.models import (
    PlatformAdmin,
    PlatformRefreshToken,
    RefreshToken,
    User,
    UserToken,
)
from app.modules.knowledge.models import Chunk, Document, FaqItem
from app.modules.tenancy.models import Company

__all__ = [
    "AuditLog",
    "Base",
    "Chunk",
    "Company",
    "Document",
    "FaqItem",
    "PlatformAdmin",
    "PlatformAuditLog",
    "PlatformRefreshToken",
    "RefreshToken",
    "User",
    "UserToken",
]
