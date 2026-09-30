"""Password hashing, JWT access tokens and opaque one-time tokens."""

import hashlib
import secrets
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from enum import StrEnum

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from app.config import Settings

_hasher = PasswordHasher()  # argon2id with library defaults (RFC 9106 low-memory profile)

# Used to keep login timing constant when the e-mail address is unknown.
_DUMMY_HASH = _hasher.hash(secrets.token_urlsafe(32))

PASSWORD_MIN_LENGTH = 12
PASSWORD_MAX_LENGTH = 128


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str | None, password: str) -> bool:
    try:
        return _hasher.verify(password_hash or _DUMMY_HASH, password) and password_hash is not None
    except (VerificationError, InvalidHashError):
        return False


def password_needs_rehash(password_hash: str) -> bool:
    return _hasher.check_needs_rehash(password_hash)


def generate_token() -> str:
    """URL-safe random token with 256 bits of entropy."""
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    # Tokens are high-entropy random values, so a fast hash is sufficient here.
    return hashlib.sha256(token.encode()).hexdigest()


class TokenScope(StrEnum):
    TENANT = "tenant"
    PLATFORM = "platform"


@dataclass(frozen=True, slots=True)
class AccessClaims:
    subject: uuid.UUID
    scope: TokenScope
    company_id: uuid.UUID | None
    role: str


class InvalidTokenError(Exception):
    pass


def create_access_token(settings: Settings, claims: AccessClaims) -> str:
    now = datetime.now(UTC)
    payload = {
        "sub": str(claims.subject),
        "scope": claims.scope.value,
        "cid": str(claims.company_id) if claims.company_id else None,
        "role": claims.role,
        "typ": "access",
        "iat": now,
        "exp": now + timedelta(seconds=settings.access_token_ttl_seconds),
        "jti": secrets.token_hex(8),
    }
    return jwt.encode(
        payload, settings.jwt_secret.get_secret_value(), algorithm=settings.jwt_algorithm
    )


def decode_access_token(settings: Settings, token: str) -> AccessClaims:
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret.get_secret_value(),
            algorithms=[settings.jwt_algorithm],
            options={"require": ["sub", "exp", "iat", "typ", "scope"]},
        )
        if payload["typ"] != "access":
            raise InvalidTokenError("wrong token type")
        company_id = payload.get("cid")
        return AccessClaims(
            subject=uuid.UUID(payload["sub"]),
            scope=TokenScope(payload["scope"]),
            company_id=uuid.UUID(company_id) if company_id else None,
            role=str(payload.get("role", "")),
        )
    except (jwt.PyJWTError, ValueError, KeyError) as exc:
        raise InvalidTokenError(str(exc)) from exc
