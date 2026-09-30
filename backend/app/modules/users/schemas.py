from pydantic import BaseModel

from app.modules.auth.models import UserRole
from app.modules.auth.schemas import Email, Name, UserOut


class InviteUserRequest(BaseModel):
    email: Email
    full_name: Name | None = None
    role: UserRole = UserRole.OPERATOR


class UpdateUserRequest(BaseModel):
    full_name: Name | None = None
    role: UserRole | None = None
    is_active: bool | None = None


class UserListResponse(BaseModel):
    items: list[UserOut]
