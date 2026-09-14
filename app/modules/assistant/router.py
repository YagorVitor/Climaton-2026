from typing import Annotated

from fastapi import APIRouter, Depends, Request

from app.core.errors import ServiceUnavailableError
from app.modules.assistant.schemas import AssistantContext, AssistantRequest, AssistantResponse
from app.modules.assistant.service import RegionalAssistantService
from app.modules.auth.dependencies import AuthenticatedIdentity, current_manager

router = APIRouter(prefix="/manager/assistant")


def get_assistant(request: Request) -> RegionalAssistantService:
    service = getattr(request.app.state, "regional_assistant", None)
    if not isinstance(service, RegionalAssistantService):
        raise ServiceUnavailableError
    return service


@router.get("/context", response_model=AssistantContext)
async def context(
    identity: Annotated[AuthenticatedIdentity, Depends(current_manager)],
    service: Annotated[RegionalAssistantService, Depends(get_assistant)],
) -> AssistantContext:
    return await service.context(identity.user)


@router.post("/questions", response_model=AssistantResponse)
async def ask(
    payload: AssistantRequest,
    identity: Annotated[AuthenticatedIdentity, Depends(current_manager)],
    service: Annotated[RegionalAssistantService, Depends(get_assistant)],
) -> AssistantResponse:
    return await service.ask(identity.user, payload.question)
