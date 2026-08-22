"""Scoped, authorized, bounded, and auditable temporary chat orchestration."""

import hashlib
import json
from collections.abc import Callable
from datetime import UTC, datetime

from app.integrations.openai.chat import (
    ChatModel,
    ChatModelContractError,
    ChatModelUnavailableError,
)
from app.modules.action_plans.models import ActionPlanRecord, ActionPlanState
from app.modules.action_plans.repository import ActionPlanRepository
from app.modules.ai.guardrails import (
    contains_high_risk_instruction,
    contains_obvious_pii,
    contains_url,
)
from app.modules.ai.models import AiPurpose, AiRunStatus
from app.modules.ai.prompts import (
    CHAT_PROMPT_VERSION,
    CHAT_SCHEMA_VERSION,
    CHAT_SCOPE_POLICY_VERSION,
)
from app.modules.ai.repository import AiRunRepository
from app.modules.auth.models import UserRecord
from app.modules.chat.errors import (
    ChatClosedError,
    ChatMessageUnsafeError,
    ChatNotFoundError,
    ChatResponseInProgressError,
    ChatResponseUnavailableError,
)
from app.modules.chat.models import (
    ChatCloseReason,
    ChatHistoryItem,
    ChatMessageRecord,
    ChatModelInput,
    ChatModelOutput,
    ChatPlanSnapshot,
    ChatScopeStatus,
    ChatSessionRecord,
    ChatSessionStatus,
    ChatTurnOutcome,
    ChatTurnReservation,
    ChatTurnStatus,
)
from app.modules.chat.repository import ChatRepository
from app.modules.questionnaires.models import QuestionnaireRecord
from app.modules.questionnaires.repository import QuestionnaireRepository

_OUT_OF_SCOPE_MESSAGE = (
    "Posso ajudar somente com este problema, o questionário e o plano de ação associado."
)
_ACTIVE_PLAN_STATES = {
    ActionPlanState.QUESTIONNAIRE_PENDING,
    ActionPlanState.GENERATING,
    ActionPlanState.READY,
    ActionPlanState.PLAN_REVIEW,
    ActionPlanState.ACCEPTED,
    ActionPlanState.IN_PROGRESS,
}


class ChatService:
    def __init__(
        self,
        *,
        repository: ChatRepository,
        action_plan_repository: ActionPlanRepository,
        questionnaire_repository: QuestionnaireRepository,
        ai_repository: AiRunRepository,
        model: ChatModel,
        model_name: str,
        max_turns: int,
        history_message_limit: int,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self._repository = repository
        self._action_plan_repository = action_plan_repository
        self._questionnaire_repository = questionnaire_repository
        self._ai_repository = ai_repository
        self._model = model
        self._model_name = model_name
        self._max_turns = max_turns
        self._history_message_limit = history_message_limit
        self._clock = clock or (lambda: datetime.now(UTC))

    async def ensure_active(self, plan: ActionPlanRecord) -> ChatSessionRecord:
        await self._repository.ensure_ready()
        if plan.state not in _ACTIVE_PLAN_STATES:
            raise ChatClosedError
        return await self._repository.ensure_active(
            plan=plan,
            model=self._model_name,
            prompt_version=CHAT_PROMPT_VERSION,
            schema_version=CHAT_SCHEMA_VERSION,
            scope_policy_version=CHAT_SCOPE_POLICY_VERSION,
            max_turns=self._max_turns,
            created_at=self._clock(),
        )

    async def close_for_plan(
        self,
        plan: ActionPlanRecord,
        *,
        reason: ChatCloseReason,
    ) -> None:
        await self._repository.ensure_ready()
        await self._repository.close_by_plan(plan.id, reason=reason, closed_at=self._clock())

    async def send(
        self,
        user: UserRecord,
        action_plan_id: str,
        *,
        message: str,
        idempotency_key: str,
    ) -> ChatTurnOutcome:
        await self._ensure_dependencies()
        plan = await self._action_plan_repository.get(action_plan_id)
        if plan is None:
            raise ChatNotFoundError
        questionnaire = await self._questionnaire_repository.get(plan.questionnaire_id)
        if questionnaire is None or not self._is_authorized(user, plan, questionnaire):
            raise ChatNotFoundError
        if plan.state not in _ACTIVE_PLAN_STATES:
            await self._close_for_terminal_state(plan)
            raise ChatClosedError
        session = await self._repository.get_by_plan(plan.id)
        if session is None:
            session = await self.ensure_active(plan)
        if session.status is not ChatSessionStatus.ACTIVE:
            raise ChatClosedError
        normalized_message = message.strip()
        if (
            not normalized_message
            or contains_obvious_pii(normalized_message)
            or contains_url(normalized_message)
        ):
            raise ChatMessageUnsafeError
        input_hash = self._hash_text(normalized_message)
        reservation = await self._repository.reserve_turn(
            session_id=session.id,
            manager_id=user.id,
            content=normalized_message,
            input_hash=input_hash,
            idempotency_key_hash=self._hash_text(idempotency_key),
            created_at=self._clock(),
        )
        if not reservation.created:
            if reservation.assistant_message is not None:
                return ChatTurnOutcome(
                    session=reservation.session,
                    user_message=reservation.user_message,
                    assistant_message=reservation.assistant_message,
                )
            if reservation.user_message.turn_status is ChatTurnStatus.PENDING:
                raise ChatResponseInProgressError
            raise ChatResponseUnavailableError
        if contains_high_risk_instruction(normalized_message):
            output = ChatModelOutput(
                session_id=session.id,
                scope_status=ChatScopeStatus.OUT_OF_SCOPE,
                answer=_OUT_OF_SCOPE_MESSAGE,
                source_ids=[],
            )
            assistant = await self._repository.complete_turn(
                reservation.user_message.id,
                output=output,
                assistant_content=_OUT_OF_SCOPE_MESSAGE,
                ai_run_id=None,
                created_at=self._clock(),
            )
            return ChatTurnOutcome(
                session=reservation.session,
                user_message=reservation.user_message.model_copy(
                    update={
                        "turn_status": ChatTurnStatus.COMPLETED,
                        "scope_status": ChatScopeStatus.OUT_OF_SCOPE,
                    }
                ),
                assistant_message=assistant,
            )
        history = await self._repository.recent_messages(
            session.id,
            limit=self._history_message_limit,
        )
        payload = self._model_input(
            session=session,
            plan=plan,
            questionnaire=questionnaire,
            history=history,
            user_message=normalized_message,
        )
        run = await self._ai_repository.create_or_get(
            purpose=AiPurpose.CHAT_RESPONSE,
            resource_id=reservation.user_message.id,
            model=self._model_name,
            prompt_version=CHAT_PROMPT_VERSION,
            schema_version=CHAT_SCHEMA_VERSION,
            source_ids=payload.allowed_source_ids,
            input_hash=self._hash(payload.model_dump(mode="json")),
            created_at=self._clock(),
        )
        if run.status is AiRunStatus.COMPLETED:
            if not isinstance(run.output, ChatModelOutput):
                await self._fail_turn(reservation.user_message.id, "AI_RUN_OUTPUT_MISSING")
                raise ChatResponseUnavailableError
            return await self._persist_model_output(
                reservation=reservation,
                output=run.output,
                payload=payload,
                ai_run_id=run.id,
            )
        if run.status is AiRunStatus.RUNNING:
            raise ChatResponseInProgressError
        if run.status is AiRunStatus.FAILED:
            await self._fail_turn(reservation.user_message.id, "AI_RUN_FAILED")
            raise ChatResponseUnavailableError
        running = await self._ai_repository.mark_running(run.id, started_at=self._clock())
        try:
            result = await self._model.respond(
                payload,
                ai_run_id=running.id,
                safety_identifier=self._safety_identifier(user.id),
            )
            self._validate_output(result.output, payload)
        except ChatModelContractError:
            await self._ai_repository.mark_failed(
                running.id,
                error_code="MODEL_CONTRACT_ERROR",
                completed_at=self._clock(),
            )
            await self._fail_turn(reservation.user_message.id, "MODEL_CONTRACT_ERROR")
            raise ChatResponseUnavailableError from None
        except ChatModelUnavailableError:
            await self._ai_repository.mark_failed(
                running.id,
                error_code="MODEL_UNAVAILABLE",
                completed_at=self._clock(),
            )
            await self._fail_turn(reservation.user_message.id, "MODEL_UNAVAILABLE")
            raise ChatResponseUnavailableError from None
        except Exception:
            await self._ai_repository.mark_failed(
                running.id,
                error_code="INTERNAL_AI_ERROR",
                completed_at=self._clock(),
            )
            await self._fail_turn(reservation.user_message.id, "INTERNAL_AI_ERROR")
            raise ChatResponseUnavailableError from None
        completed = await self._ai_repository.mark_completed(
            running.id,
            result=result,
            completed_at=self._clock(),
        )
        if not isinstance(completed.output, ChatModelOutput):
            await self._fail_turn(reservation.user_message.id, "AI_RUN_OUTPUT_MISSING")
            raise ChatResponseUnavailableError
        return await self._persist_model_output(
            reservation=reservation,
            output=completed.output,
            payload=payload,
            ai_run_id=completed.id,
        )

    async def _persist_model_output(
        self,
        *,
        reservation: ChatTurnReservation,
        output: ChatModelOutput,
        payload: ChatModelInput,
        ai_run_id: str,
    ) -> ChatTurnOutcome:
        self._validate_output(output, payload)
        if output.scope_status is ChatScopeStatus.OUT_OF_SCOPE:
            message = _OUT_OF_SCOPE_MESSAGE
            persisted_output = output.model_copy(update={"answer": message, "source_ids": []})
        else:
            message = output.answer
            persisted_output = output
        assistant = await self._repository.complete_turn(
            reservation.user_message.id,
            output=persisted_output,
            assistant_content=message,
            ai_run_id=ai_run_id,
            created_at=self._clock(),
        )
        user_message = reservation.user_message.model_copy(
            update={
                "turn_status": ChatTurnStatus.COMPLETED,
                "scope_status": persisted_output.scope_status,
                "ai_run_id": ai_run_id,
            }
        )
        return ChatTurnOutcome(
            session=reservation.session,
            user_message=user_message,
            assistant_message=assistant,
        )

    async def _ensure_dependencies(self) -> None:
        await self._repository.ensure_ready()
        await self._action_plan_repository.ensure_ready()
        await self._questionnaire_repository.ensure_ready()
        await self._ai_repository.ensure_ready()

    async def _fail_turn(self, user_message_id: str, error_code: str) -> None:
        await self._repository.fail_turn(user_message_id, error_code=error_code)

    async def _close_for_terminal_state(self, plan: ActionPlanRecord) -> None:
        if plan.state is ActionPlanState.REJECTED:
            reason = ChatCloseReason.PLAN_REJECTED
        elif plan.state is ActionPlanState.COMPLETED_REPORTED:
            reason = ChatCloseReason.RESOLUTION_REPORTED
        else:
            reason = ChatCloseReason.STEPS_COMPLETED
        await self.close_for_plan(plan, reason=reason)

    @staticmethod
    def _is_authorized(
        user: UserRecord,
        plan: ActionPlanRecord,
        questionnaire: QuestionnaireRecord,
    ) -> bool:
        return (
            user.jurisdiction_confirmed
            and plan.manager_id == user.id
            and questionnaire.manager_id == user.id
            and questionnaire.context.jurisdiction_city == user.jurisdiction.city
            and questionnaire.context.jurisdiction_state == user.jurisdiction.state
            and questionnaire.context.sector is user.sector
        )

    @staticmethod
    def _model_input(
        *,
        session: ChatSessionRecord,
        plan: ActionPlanRecord,
        questionnaire: QuestionnaireRecord,
        history: list[ChatMessageRecord],
        user_message: str,
    ) -> ChatModelInput:
        source_ids = [questionnaire.context.source_id]
        for criterion in questionnaire.context.criteria:
            source_ids.extend(criterion.source_ids)
        source_ids.extend(plan.source_ids)
        return ChatModelInput(
            session_id=session.id,
            action_plan_id=plan.id,
            problem_id=plan.problem_id,
            context=questionnaire.context,
            questions=questionnaire.questions,
            answers=questionnaire.answers,
            plan=ChatPlanSnapshot(
                state=plan.state,
                objective=plan.objective,
                rationale=plan.rationale,
                assumptions=plan.assumptions,
                source_ids=plan.source_ids,
                steps=plan.steps,
                completed_steps=plan.completed_steps,
                total_steps=plan.total_steps,
            ),
            history=[
                ChatHistoryItem(role=message.role, content=message.content) for message in history
            ],
            user_message=user_message,
            allowed_source_ids=list(dict.fromkeys(source_ids)),
        )

    @staticmethod
    def _validate_output(output: ChatModelOutput, payload: ChatModelInput) -> None:
        if output.session_id != payload.session_id:
            raise ChatModelContractError("Chat session identity mismatch")
        if not set(output.source_ids).issubset(payload.allowed_source_ids):
            raise ChatModelContractError("Chat response referenced an unauthorized source")
        if (
            contains_obvious_pii(output.answer)
            or contains_url(output.answer)
            or contains_high_risk_instruction(output.answer)
        ):
            raise ChatModelContractError("Chat response contains unsafe content")

    @staticmethod
    def _hash(value: object) -> str:
        serialized = json.dumps(value, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
        return hashlib.sha256(serialized.encode()).hexdigest()

    @staticmethod
    def _hash_text(value: str) -> str:
        return hashlib.sha256(value.encode()).hexdigest()

    @staticmethod
    def _safety_identifier(manager_id: str) -> str:
        return hashlib.sha256(f"climaton-chat:{manager_id}".encode()).hexdigest()
