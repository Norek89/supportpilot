import uuid

from fastapi import APIRouter, Depends, status

from app.config import Settings, get_settings
from app.db import TenantSession, get_session
from app.mail.sender import EmailDispatcher, get_dispatcher
from app.modules.auth.deps import CurrentUser, require_company_admin
from app.modules.auth.schemas import UserOut
from app.modules.users.schemas import InviteUserRequest, UpdateUserRequest, UserListResponse
from app.modules.users.service import UserService

router = APIRouter(prefix="/users", tags=["users"])


def get_user_service(
    session: TenantSession = Depends(get_session),
    settings: Settings = Depends(get_settings),
    dispatcher: EmailDispatcher = Depends(get_dispatcher),
) -> UserService:
    return UserService(session, settings, dispatcher)


@router.get("", response_model=UserListResponse)
async def list_users(
    current: CurrentUser = Depends(require_company_admin),
    service: UserService = Depends(get_user_service),
) -> UserListResponse:
    users = await service.list_users(current)
    return UserListResponse(items=[UserOut.model_validate(u) for u in users])


@router.post("", response_model=UserOut, status_code=status.HTTP_201_CREATED)
async def invite_user(
    data: InviteUserRequest,
    current: CurrentUser = Depends(require_company_admin),
    service: UserService = Depends(get_user_service),
) -> UserOut:
    return UserOut.model_validate(await service.invite(current, data))


@router.patch("/{user_id}", response_model=UserOut)
async def update_user(
    user_id: uuid.UUID,
    data: UpdateUserRequest,
    current: CurrentUser = Depends(require_company_admin),
    service: UserService = Depends(get_user_service),
) -> UserOut:
    return UserOut.model_validate(await service.update(current, user_id, data))


@router.post("/{user_id}/resend-invitation", status_code=status.HTTP_204_NO_CONTENT)
async def resend_invitation(
    user_id: uuid.UUID,
    current: CurrentUser = Depends(require_company_admin),
    service: UserService = Depends(get_user_service),
) -> None:
    await service.resend_invitation(current, user_id)
