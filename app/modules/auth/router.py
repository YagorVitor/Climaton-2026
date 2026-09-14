"""Versioned registration and session endpoints."""

from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response, status

from app.modules.auth.dependencies import (
    AuthenticatedIdentity,
    current_identity,
    get_identity_service,
)
from app.modules.auth.schemas import (
    LoginRequest,
    LoginResponse,
    RefreshRequest,
    RegisterRequest,
    RegistrationResponse,
    TokenResponse,
    UserResponse,
)
from app.modules.auth.service import IdentityService

router = APIRouter(prefix="/auth")


@router.get("/me", response_model=UserResponse)
async def current_user(
    identity: Annotated[AuthenticatedIdentity, Depends(current_identity)],
) -> UserResponse:
    return UserResponse.model_validate(identity.user.model_dump())


@router.post("/register", response_model=RegistrationResponse, status_code=status.HTTP_201_CREATED)
async def register(
    payload: RegisterRequest,
    request: Request,
    service: Annotated[IdentityService, Depends(get_identity_service)],
) -> RegistrationResponse:
    return await service.register(payload, request_id=request.state.request_id)


@router.post("/login", response_model=LoginResponse)
async def login(
    payload: LoginRequest,
    request: Request,
    service: Annotated[IdentityService, Depends(get_identity_service)],
) -> LoginResponse:
    return await service.login(payload, request_id=request.state.request_id)


@router.post("/refresh", response_model=TokenResponse)
async def refresh(
    payload: RefreshRequest,
    request: Request,
    service: Annotated[IdentityService, Depends(get_identity_service)],
) -> TokenResponse:
    return await service.refresh(
        payload.refresh_token.get_secret_value(), request_id=request.state.request_id
    )


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    request: Request,
    identity: Annotated[AuthenticatedIdentity, Depends(current_identity)],
    service: Annotated[IdentityService, Depends(get_identity_service)],
) -> Response:
    await service.logout(identity.session, identity.user, request_id=request.state.request_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
