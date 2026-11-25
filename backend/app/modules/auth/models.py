import uuid
from datetime import datetime
from enum import StrEnum

from sqlalchemy import ForeignKey, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.types import str_enum
from app.db import Base, TenantMixin, TimestampMixin, UUIDPrimaryKeyMixin


class UserRole(StrEnum):
    COMPANY_ADMIN = "company_admin"
    OPERATOR = "operator"


class TokenPurpose(StrEnum):
    EMAIL_VERIFICATION = "email_verification"
    PASSWORD_RESET = "password_reset"  # noqa: S105 - enum value, not a secret
    INVITATION = "invitation"


class User(UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin, Base):
    """A member of a company. One e-mail address belongs to exactly one company (MVP)."""

    __tablename__ = "users"

    # Always stored lower-case (normalised by the API schemas).
    email: Mapped[str] = mapped_column(String(320), unique=True)
    # NULL until an invited user sets a password.
    password_hash: Mapped[str | None] = mapped_column(String(255))
    full_name: Mapped[str | None] = mapped_column(String(200))
    role: Mapped[UserRole] = mapped_column(str_enum(UserRole, "user_role"))
    is_active: Mapped[bool] = mapped_column(default=True)
    email_verified_at: Mapped[datetime | None]
    last_login_at: Mapped[datetime | None]
    # Notifications up to this time count as read (bell in the app).
    notifications_seen_at: Mapped[datetime | None]

    @property
    def is_email_verified(self) -> bool:
        return self.email_verified_at is not None


class UserToken(UUIDPrimaryKeyMixin, TenantMixin, Base):
    """Single-use token for e-mail verification, password reset and invitations."""

    __tablename__ = "user_tokens"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    purpose: Mapped[TokenPurpose] = mapped_column(str_enum(TokenPurpose, "token_purpose"))
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime]
    used_at: Mapped[datetime | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class RotatingTokenMixin:
    """Columns shared by tenant and platform refresh tokens."""

    family_id: Mapped[uuid.UUID] = mapped_column(index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime]
    rotated_at: Mapped[datetime | None]
    revoked_at: Mapped[datetime | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class RefreshToken(UUIDPrimaryKeyMixin, TenantMixin, RotatingTokenMixin, Base):
    """Rotating refresh token. Reuse of a rotated token revokes the whole family."""

    __tablename__ = "refresh_tokens"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )


class PlatformAdmin(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Superadmin of the platform. Deliberately not a tenant user."""

    __tablename__ = "platform_admins"

    # Always stored lower-case (normalised by the API schemas).
    email: Mapped[str] = mapped_column(String(320), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    full_name: Mapped[str | None] = mapped_column(String(200))
    is_active: Mapped[bool] = mapped_column(default=True)
    last_login_at: Mapped[datetime | None]


class PlatformRefreshToken(UUIDPrimaryKeyMixin, RotatingTokenMixin, Base):
    __tablename__ = "platform_refresh_tokens"

    admin_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("platform_admins.id", ondelete="CASCADE"), index=True
    )
