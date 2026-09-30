import uuid
from datetime import UTC, datetime, timedelta

import jwt
import pytest

from app.config import Settings
from app.core.security import (
    AccessClaims,
    InvalidTokenError,
    TokenScope,
    create_access_token,
    decode_access_token,
    hash_password,
    hash_token,
    verify_password,
)


def test_password_hash_roundtrip() -> None:
    hashed = hash_password("korrekt-pferd-batterie")
    assert hashed.startswith("$argon2id$")
    assert verify_password(hashed, "korrekt-pferd-batterie")
    assert not verify_password(hashed, "falsch")


def test_verify_password_without_hash_is_false() -> None:
    assert not verify_password(None, "anything")


def test_token_hash_is_deterministic_and_not_plaintext() -> None:
    assert hash_token("abc") == hash_token("abc")
    assert hash_token("abc") != "abc"
    assert len(hash_token("abc")) == 64


def _claims() -> AccessClaims:
    return AccessClaims(
        subject=uuid.uuid4(), scope=TokenScope.TENANT, company_id=uuid.uuid4(), role="operator"
    )


def test_access_token_roundtrip(settings: Settings) -> None:
    claims = _claims()
    assert decode_access_token(settings, create_access_token(settings, claims)) == claims


def test_tampered_token_rejected(settings: Settings) -> None:
    token = create_access_token(settings, _claims())
    header, payload, signature = token.split(".")
    with pytest.raises(InvalidTokenError):
        decode_access_token(settings, f"{header}.{payload}.{signature[::-1]}")


def test_token_signed_with_other_secret_rejected(settings: Settings) -> None:
    now = datetime.now(UTC)
    forged = jwt.encode(
        {
            "sub": str(uuid.uuid4()),
            "scope": "tenant",
            "typ": "access",
            "iat": now,
            "exp": now + timedelta(minutes=5),
        },
        "another-secret-that-is-long-enough-123456",
        algorithm="HS256",
    )
    with pytest.raises(InvalidTokenError):
        decode_access_token(settings, forged)


def test_expired_token_rejected(settings: Settings) -> None:
    now = datetime.now(UTC)
    expired = jwt.encode(
        {
            "sub": str(uuid.uuid4()),
            "scope": "tenant",
            "typ": "access",
            "iat": now - timedelta(hours=1),
            "exp": now - timedelta(minutes=1),
        },
        settings.jwt_secret.get_secret_value(),
        algorithm="HS256",
    )
    with pytest.raises(InvalidTokenError):
        decode_access_token(settings, expired)


def test_none_algorithm_rejected(settings: Settings) -> None:
    unsigned = jwt.encode(
        {
            "sub": str(uuid.uuid4()),
            "scope": "tenant",
            "typ": "access",
            "iat": datetime.now(UTC),
            "exp": datetime.now(UTC) + timedelta(minutes=5),
        },
        key=None,
        algorithm="none",
    )
    with pytest.raises(InvalidTokenError):
        decode_access_token(settings, unsigned)
