"""Versioned chat session, message, context, and model contracts."""

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.modules.action_plans.models import ActionPlanState, ActionPlanStepRecord
from app.modules.questionnaires.models import (
    QuestionnaireAnswer,
    QuestionnaireContextSnapshot,
    QuestionnaireQuestion,
)


class StrictModel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class ChatSessionStatus(StrEnum):
    ACTIVE = "ACTIVE"
    CLOSED = "CLOSED"


class ChatCloseReason(StrEnum):
    PLAN_REJECTED = "PLAN_REJECTED"
    STEPS_COMPLETED = "STEPS_COMPLETED"
    RESOLUTION_REPORTED = "RESOLUTION_REPORTED"


class ChatMessageRole(StrEnum):
    USER = "USER"
    ASSISTANT = "ASSISTANT"


class ChatTurnStatus(StrEnum):
    PENDING = "PENDING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"


class ChatScopeStatus(StrEnum):
    IN_SCOPE = "IN_SCOPE"
    OUT_OF_SCOPE = "OUT_OF_SCOPE"


class ChatSessionRecord(StrictModel):
    id: str
    action_plan_id: str
    questionnaire_id: str
    problem_id: str
    manager_id: str
    status: ChatSessionStatus
    close_reason: ChatCloseReason | None = None
    model: str
    prompt_version: str
    schema_version: str
    scope_policy_version: str
    max_turns: int = Field(ge=1, le=200)
    turn_count: int = Field(ge=0, le=200)
    created_at: datetime
    updated_at: datetime
    last_message_at: datetime | None = None
    closed_at: datetime | None = None

    @model_validator(mode="after")
    def closed_session_must_have_close_metadata(self) -> "ChatSessionRecord":
        if self.status is ChatSessionStatus.CLOSED and (
            self.close_reason is None or self.closed_at is None
        ):
            raise ValueError("closed chat session requires reason and timestamp")
        return self


class ChatMessageRecord(StrictModel):
    id: str
    session_id: str
    turn_id: str
    role: ChatMessageRole
    content: str = Field(min_length=1, max_length=4_000)
    turn_status: ChatTurnStatus
    scope_status: ChatScopeStatus | None = None
    source_ids: list[str] = Field(default_factory=list, max_length=50)
    ai_run_id: str | None = None
    idempotency_key_hash: str | None = None
    input_hash: str | None = None
    error_code: str | None = None
    created_at: datetime


class ChatHistoryItem(StrictModel):
    role: ChatMessageRole
    content: str = Field(min_length=1, max_length=4_000)


class ChatPlanSnapshot(StrictModel):
    state: ActionPlanState
    objective: str | None
    rationale: str | None
    assumptions: list[str] = Field(max_length=20)
    source_ids: list[str] = Field(max_length=50)
    steps: list[ActionPlanStepRecord] = Field(max_length=20)
    completed_steps: int = Field(ge=0)
    total_steps: int = Field(ge=0)


class ChatModelInput(StrictModel):
    session_id: str
    action_plan_id: str
    problem_id: str
    context: QuestionnaireContextSnapshot
    questions: list[QuestionnaireQuestion] = Field(min_length=5, max_length=5)
    answers: list[QuestionnaireAnswer] = Field(max_length=5)
    plan: ChatPlanSnapshot
    history: list[ChatHistoryItem] = Field(max_length=40)
    user_message: str = Field(min_length=1, max_length=2_000)
    allowed_source_ids: list[str] = Field(min_length=1, max_length=50)


class ChatModelOutput(StrictModel):
    session_id: str
    scope_status: ChatScopeStatus
    answer: str = Field(min_length=1, max_length=4_000)
    source_ids: list[str] = Field(max_length=50)

    @model_validator(mode="after")
    def source_ids_must_be_unique(self) -> "ChatModelOutput":
        if len(self.source_ids) != len(set(self.source_ids)):
            raise ValueError("chat source IDs must be unique")
        return self


class ChatTurnReservation(StrictModel):
    session: ChatSessionRecord
    user_message: ChatMessageRecord
    assistant_message: ChatMessageRecord | None = None
    created: bool


class ChatTurnOutcome(StrictModel):
    session: ChatSessionRecord
    user_message: ChatMessageRecord
    assistant_message: ChatMessageRecord
