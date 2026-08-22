"""Authenticated manager contracts for scoped chat messages."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.modules.chat.models import (
    ChatMessageRecord,
    ChatMessageRole,
    ChatScopeStatus,
    ChatSessionStatus,
    ChatTurnStatus,
)


class SendChatMessageRequest(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    message: str = Field(min_length=1, max_length=2_000)


class ChatMessageResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str
    role: ChatMessageRole
    content: str
    turn_status: ChatTurnStatus
    scope_status: ChatScopeStatus | None
    source_ids: list[str]
    created_at: datetime

    @classmethod
    def from_record(cls, record: ChatMessageRecord) -> "ChatMessageResponse":
        return cls(
            id=record.id,
            role=record.role,
            content=record.content,
            turn_status=record.turn_status,
            scope_status=record.scope_status,
            source_ids=record.source_ids,
            created_at=record.created_at,
        )


class ChatTurnResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    session_id: str
    session_status: ChatSessionStatus
    remaining_turns: int = Field(ge=0)
    user_message: ChatMessageResponse
    assistant_message: ChatMessageResponse
