import uuid
from typing import Annotated, Literal

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    StringConstraints,
    model_validator,
)

from app.core.security import PASSWORD_MAX_LENGTH, PASSWORD_MIN_LENGTH
from app.modules.auth.models import UserRole
from app.modules.tenancy.models import Locale

Password = Annotated[str, Field(min_length=PASSWORD_MIN_LENGTH, max_length=PASSWORD_MAX_LENGTH)]
Token = Annotated[
    str, StringConstraints(min_length=20, max_length=128, pattern=r"^[A-Za-z0-9_\-]+$")
]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
# E-mail addresses are compared case-insensitively, so they are stored lower-case.
Email = Annotated[EmailStr, AfterValidator(str.lower)]
CompanyName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=200)]


def _check_password_not_email(password: str, email: str) -> None:
    local_part = email.split("@", 1)[0].lower()
    if len(local_part) >= 4 and local_part in password.lower():
        raise ValueError("password_contains_email")
    if len(set(password)) < 4:
        raise ValueError("password_too_simple")


class RegisterRequest(BaseModel):
    company_name: CompanyName
    full_name: Name | None = None
    email: Email
    password: Password
    locale: Locale = Locale.DE
    accept_terms: Literal[True]

    @model_validator(mode="after")
    def _password_rules(self) -> "RegisterRequest":
        _check_password_not_email(self.password, self.email)
        return self


class LoginRequest(BaseModel):
    email: Email
    # No min length here: never tell attackers anything about the password policy on login.
    password: Annotated[str, Field(min_length=1, max_length=PASSWORD_MAX_LENGTH)]


class EmailRequest(BaseModel):
    email: Email


class TokenRequest(BaseModel):
    token: Token


class ResetPasswordRequest(BaseModel):
    token: Token
    password: Password

    @model_validator(mode="after")
    def _password_rules(self) -> "ResetPasswordRequest":
        if len(set(self.password)) < 4:
            raise ValueError("password_too_simple")
        return self


class AcceptInvitationRequest(ResetPasswordRequest):
    full_name: Name | None = None


class ChangePasswordRequest(BaseModel):
    current_password: Annotated[str, Field(min_length=1, max_length=PASSWORD_MAX_LENGTH)]
    new_password: Password

    @model_validator(mode="after")
    def _password_rules(self) -> "ChangePasswordRequest":
        if len(set(self.new_password)) < 4:
            raise ValueError("password_too_simple")
        if self.new_password == self.current_password:
            raise ValueError("password_unchanged")
        return self


class CompanyOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    slug: str
    default_locale: Locale


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
    full_name: str | None
    role: UserRole
    is_active: bool
    is_email_verified: bool


class MeResponse(UserOut):
    company: CompanyOut


class PlatformAdminOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
    full_name: str | None


class CsrfResponse(BaseModel):
    csrf_token: str


class AcceptedResponse(BaseModel):
    status: Literal["accepted"] = "accepted"
