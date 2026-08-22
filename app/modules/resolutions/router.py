"""Private resolution submission and report retrieval endpoints."""

from typing import Annotated

from fastapi import APIRouter, Depends, Header, status

from app.modules.auth.dependencies import AuthenticatedIdentity, current_manager
from app.modules.resolutions.dependencies import get_resolution_service
from app.modules.resolutions.schemas import ResolutionResponse, SubmitResolutionRequest
from app.modules.resolutions.service import ResolutionService

router = APIRouter(prefix="/manager/action-plans")

IdempotencyKey = Annotated[
    str,
    Header(
        alias="Idempotency-Key",
        min_length=16,
        max_length=128,
        pattern=r"^[A-Za-z0-9._:-]+$",
    ),
]


@router.post(
    "/{action_plan_id}/resolution",
    response_model=ResolutionResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def submit_resolution(
    action_plan_id: str,
    payload: SubmitResolutionRequest,
    idempotency_key: IdempotencyKey,
    identity: Annotated[AuthenticatedIdentity, Depends(current_manager)],
    service: Annotated[ResolutionService, Depends(get_resolution_service)],
) -> ResolutionResponse:
    resolution = await service.submit(
        identity.user,
        action_plan_id,
        statement=payload.to_statement(),
        idempotency_key=idempotency_key,
    )
    return ResolutionResponse.from_record(resolution)


@router.get("/{action_plan_id}/resolution", response_model=ResolutionResponse)
async def get_resolution(
    action_plan_id: str,
    identity: Annotated[AuthenticatedIdentity, Depends(current_manager)],
    service: Annotated[ResolutionService, Depends(get_resolution_service)],
) -> ResolutionResponse:
    return ResolutionResponse.from_record(await service.get_for_plan(identity.user, action_plan_id))
