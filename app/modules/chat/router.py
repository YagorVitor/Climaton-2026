"""Authenticated endpoint for one bounded, scoped chat turn."""

from typing import Annotated

from fastapi import APIRouter, Depends, Header

from app.modules.auth.dependencies import AuthenticatedIdentity, current_manager
from app.modules.chat.dependencies import get_chat_service
from app.modules.chat.schemas import ChatMessageResponse, ChatTurnResponse, SendChatMessageRequest
from app.modules.chat.service import ChatService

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


@router.post("/{action_plan_id}/chat/messages", response_model=ChatTurnResponse)
async def send_chat_message(
    action_plan_id: str,
    payload: SendChatMessageRequest,
    idempotency_key: IdempotencyKey,
    identity: Annotated[AuthenticatedIdentity, Depends(current_manager)],
    service: Annotated[ChatService, Depends(get_chat_service)],
) -> ChatTurnResponse:
    outcome = await service.send(
        identity.user,
        action_plan_id,
        message=payload.message,
        idempotency_key=idempotency_key,
    )
    return ChatTurnResponse(
        session_id=outcome.session.id,
        session_status=outcome.session.status,
        remaining_turns=max(outcome.session.max_turns - outcome.session.turn_count, 0),
        user_message=ChatMessageResponse.from_record(outcome.user_message),
        assistant_message=ChatMessageResponse.from_record(outcome.assistant_message),
    )
