"""Manager-owned profile endpoint."""

from typing import Annotated

from fastapi import APIRouter, Depends, Request

from app.modules.auth.dependencies import (
    AuthenticatedIdentity,
    current_manager,
    get_identity_service,
)
from app.modules.auth.schemas import ProfileUpdateRequest, UserResponse
from app.modules.auth.service import IdentityService

router = APIRouter(prefix="/manager")


@router.patch("/profile", response_model=UserResponse)
async def update_profile(
    payload: ProfileUpdateRequest,
    request: Request,
    identity: Annotated[AuthenticatedIdentity, Depends(current_manager)],
    service: Annotated[IdentityService, Depends(get_identity_service)],
) -> UserResponse:
    return await service.update_profile(identity.user, payload, request_id=request.state.request_id)
