"""Deterministic scoped-chat repository and model doubles."""

from datetime import datetime
from uuid import uuid4

from app.integrations.openai.chat import ChatModelContractError, ChatModelResult
from app.integrations.openai.responses import ModelUsage
from app.modules.action_plans.models import ActionPlanRecord
from app.modules.chat.errors import (
    ChatClosedError,
    ChatIdempotencyConflictError,
    ChatLimitExceededError,
    ChatResponseUnavailableError,
)
from app.modules.chat.models import (
    ChatCloseReason,
    ChatMessageRecord,
    ChatMessageRole,
    ChatModelInput,
    ChatModelOutput,
    ChatScopeStatus,
    ChatSessionRecord,
    ChatSessionStatus,
    ChatTurnReservation,
    ChatTurnStatus,
)


def chat_output(payload: ChatModelInput) -> ChatModelOutput:
    return ChatModelOutput(
        session_id=payload.session_id,
        scope_status=ChatScopeStatus.IN_SCOPE,
        answer="A sugestão é revisar a etapa e confirmar sua adequação com a equipe competente.",
        source_ids=[payload.allowed_source_ids[0]],
    )


class FakeChatModel:
    def __init__(self, *, mutation: str | None = None) -> None:
        self.mutation = mutation
        self.calls: list[ChatModelInput] = []
        self.safety_identifiers: list[str] = []

    async def respond(
        self,
        payload: ChatModelInput,
        *,
        ai_run_id: str,
        safety_identifier: str,
    ) -> ChatModelResult:
        self.calls.append(payload)
        self.safety_identifiers.append(safety_identifier)
        if self.mutation == "contract_error":
            raise ChatModelContractError("Synthetic contract error")
        output = chat_output(payload)
        if self.mutation == "out_of_scope":
            output = output.model_copy(
                update={
                    "scope_status": ChatScopeStatus.OUT_OF_SCOPE,
                    "answer": "Conteúdo que o backend não deve exibir.",
                    "source_ids": [],
                }
            )
        elif self.mutation == "foreign_source":
            output = output.model_copy(update={"source_ids": ["foreign-source"]})
        elif self.mutation == "pii":
            output = output.model_copy(update={"answer": "Contate pessoa@example.org"})
        elif self.mutation == "url":
            output = output.model_copy(update={"answer": "Consulte https://example.org"})
        return ChatModelResult(
            response_id=f"response-{ai_run_id}",
            output=output,
            usage=ModelUsage(input_tokens=160, output_tokens=60, total_tokens=220),
            latency_ms=18,
        )


class InMemoryChatRepository:
    def __init__(self) -> None:
        self.sessions: dict[str, ChatSessionRecord] = {}
        self.messages: dict[str, ChatMessageRecord] = {}

    async def ensure_ready(self) -> None:
        return None

    async def ensure_active(
        self,
        *,
        plan: ActionPlanRecord,
        model: str,
        prompt_version: str,
        schema_version: str,
        scope_policy_version: str,
        max_turns: int,
        created_at: datetime,
    ) -> ChatSessionRecord:
        for session in self.sessions.values():
            if session.action_plan_id == plan.id:
                return session
        identifier = str(uuid4())
        session = ChatSessionRecord(
            id=identifier,
            action_plan_id=plan.id,
            questionnaire_id=plan.questionnaire_id,
            problem_id=plan.problem_id,
            manager_id=plan.manager_id,
            status=ChatSessionStatus.ACTIVE,
            model=model,
            prompt_version=prompt_version,
            schema_version=schema_version,
            scope_policy_version=scope_policy_version,
            max_turns=max_turns,
            turn_count=0,
            created_at=created_at,
            updated_at=created_at,
        )
        self.sessions[identifier] = session
        return session

    async def get_by_plan(self, action_plan_id: str) -> ChatSessionRecord | None:
        return next(
            (
                session
                for session in self.sessions.values()
                if session.action_plan_id == action_plan_id
            ),
            None,
        )

    async def reserve_turn(
        self,
        *,
        session_id: str,
        manager_id: str,
        content: str,
        input_hash: str,
        idempotency_key_hash: str,
        created_at: datetime,
    ) -> ChatTurnReservation:
        session = self.sessions[session_id]
        if session.manager_id != manager_id or session.status is not ChatSessionStatus.ACTIVE:
            raise ChatClosedError
        existing = next(
            (
                message
                for message in self.messages.values()
                if message.session_id == session_id
                and message.idempotency_key_hash == idempotency_key_hash
            ),
            None,
        )
        if existing is not None:
            if existing.input_hash != input_hash:
                raise ChatIdempotencyConflictError
            assistant = next(
                (
                    message
                    for message in self.messages.values()
                    if message.turn_id == existing.turn_id
                    and message.role is ChatMessageRole.ASSISTANT
                ),
                None,
            )
            return ChatTurnReservation(
                session=session,
                user_message=existing,
                assistant_message=assistant,
                created=False,
            )
        if session.turn_count >= session.max_turns:
            raise ChatLimitExceededError
        turn_id = str(uuid4())
        user_message = ChatMessageRecord(
            id=str(uuid4()),
            session_id=session_id,
            turn_id=turn_id,
            role=ChatMessageRole.USER,
            content=content,
            turn_status=ChatTurnStatus.PENDING,
            idempotency_key_hash=idempotency_key_hash,
            input_hash=input_hash,
            created_at=created_at,
        )
        self.messages[user_message.id] = user_message
        updated_session = session.model_copy(
            update={
                "turn_count": session.turn_count + 1,
                "last_message_at": created_at,
                "updated_at": created_at,
            }
        )
        self.sessions[session_id] = updated_session
        return ChatTurnReservation(
            session=updated_session,
            user_message=user_message,
            created=True,
        )

    async def recent_messages(
        self,
        session_id: str,
        *,
        limit: int,
    ) -> list[ChatMessageRecord]:
        values = [
            message
            for message in self.messages.values()
            if message.session_id == session_id and message.turn_status is ChatTurnStatus.COMPLETED
        ]
        values.sort(key=lambda item: item.created_at)
        return values[-limit:]

    async def complete_turn(
        self,
        user_message_id: str,
        *,
        output: ChatModelOutput,
        assistant_content: str,
        ai_run_id: str | None,
        created_at: datetime,
    ) -> ChatMessageRecord:
        user = self.messages[user_message_id]
        if user.turn_status is not ChatTurnStatus.PENDING:
            raise ChatResponseUnavailableError
        completed_user = user.model_copy(
            update={
                "turn_status": ChatTurnStatus.COMPLETED,
                "scope_status": output.scope_status,
                "ai_run_id": ai_run_id,
            }
        )
        self.messages[user.id] = completed_user
        assistant = ChatMessageRecord(
            id=str(uuid4()),
            session_id=user.session_id,
            turn_id=user.turn_id,
            role=ChatMessageRole.ASSISTANT,
            content=assistant_content,
            turn_status=ChatTurnStatus.COMPLETED,
            scope_status=output.scope_status,
            source_ids=output.source_ids,
            ai_run_id=ai_run_id,
            created_at=created_at,
        )
        self.messages[assistant.id] = assistant
        return assistant

    async def fail_turn(
        self,
        user_message_id: str,
        *,
        error_code: str,
    ) -> None:
        user = self.messages[user_message_id]
        self.messages[user_message_id] = user.model_copy(
            update={"turn_status": ChatTurnStatus.FAILED, "error_code": error_code}
        )

    async def close_by_plan(
        self,
        action_plan_id: str,
        *,
        reason: ChatCloseReason,
        closed_at: datetime,
    ) -> ChatSessionRecord | None:
        session = await self.get_by_plan(action_plan_id)
        if session is None:
            return None
        if session.status is ChatSessionStatus.CLOSED:
            return session
        closed = session.model_copy(
            update={
                "status": ChatSessionStatus.CLOSED,
                "close_reason": reason,
                "closed_at": closed_at,
                "updated_at": closed_at,
            }
        )
        self.sessions[session.id] = closed
        return closed
