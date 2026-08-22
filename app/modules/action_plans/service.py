"""Action-plan orchestration with deterministic authorization, states, and progress."""

import hashlib
import json
import logging
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Protocol

from app.integrations.openai.action_plans import (
    ActionPlanModel,
    ActionPlanModelContractError,
    ActionPlanModelUnavailableError,
)
from app.modules.action_plans.errors import ActionPlanNotFoundError
from app.modules.action_plans.models import (
    ActionPlanDecision,
    ActionPlanModelInput,
    ActionPlanModelOutput,
    ActionPlanRecord,
    ActionPlanState,
)
from app.modules.action_plans.repository import ActionPlanRepository
from app.modules.ai.guardrails import contains_obvious_pii, contains_url
from app.modules.ai.models import AiPurpose, AiRunStatus
from app.modules.ai.prompts import (
    ACTION_PLAN_DISCLAIMER,
    ACTION_PLAN_DISCLAIMER_VERSION,
    ACTION_PLAN_PROMPT_VERSION,
    ACTION_PLAN_REPAIR_PROMPT_VERSION,
    ACTION_PLAN_SCHEMA_VERSION,
)
from app.modules.ai.repository import AiRunRepository
from app.modules.auth.models import UserRecord
from app.modules.chat.models import ChatCloseReason, ChatSessionRecord
from app.modules.questionnaires.models import QuestionnaireRecord, QuestionnaireStatus
from app.modules.questionnaires.repository import QuestionnaireRepository

_MAX_STRUCTURED_ATTEMPTS = 2
_CHAT_ACTIVE_PLAN_STATES = {
    ActionPlanState.QUESTIONNAIRE_PENDING,
    ActionPlanState.GENERATING,
    ActionPlanState.READY,
    ActionPlanState.PLAN_REVIEW,
    ActionPlanState.ACCEPTED,
    ActionPlanState.IN_PROGRESS,
}
logger = logging.getLogger(__name__)


class ChatSessionCoordinator(Protocol):
    async def ensure_active(self, plan: ActionPlanRecord) -> ChatSessionRecord: ...

    async def close_for_plan(
        self,
        plan: ActionPlanRecord,
        *,
        reason: ChatCloseReason,
    ) -> None: ...


class ActionPlanService:
    def __init__(
        self,
        *,
        repository: ActionPlanRepository,
        questionnaire_repository: QuestionnaireRepository,
        ai_repository: AiRunRepository,
        model: ActionPlanModel,
        model_name: str,
        job_lease_seconds: int,
        chat_session_coordinator: ChatSessionCoordinator | None = None,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self._repository = repository
        self._questionnaire_repository = questionnaire_repository
        self._ai_repository = ai_repository
        self._model = model
        self._model_name = model_name
        self._job_lease_seconds = job_lease_seconds
        self._chat_session_coordinator = chat_session_coordinator
        self._clock = clock or (lambda: datetime.now(UTC))

    async def ensure_pending(self, questionnaire: QuestionnaireRecord) -> str:
        await self._repository.ensure_ready()
        plan = await self._repository.ensure_pending(
            questionnaire_id=questionnaire.id,
            problem_id=questionnaire.problem_id,
            manager_id=questionnaire.manager_id,
            model=self._model_name,
            prompt_version=ACTION_PLAN_PROMPT_VERSION,
            schema_version=ACTION_PLAN_SCHEMA_VERSION,
            disclaimer_version=ACTION_PLAN_DISCLAIMER_VERSION,
            disclaimer=ACTION_PLAN_DISCLAIMER,
            created_at=self._clock(),
        )
        if self._chat_session_coordinator is not None and plan.state in _CHAT_ACTIVE_PLAN_STATES:
            await self._chat_session_coordinator.ensure_active(plan)
        return plan.id

    async def enqueue_for_questionnaire(self, questionnaire: QuestionnaireRecord) -> str:
        if questionnaire.status is not QuestionnaireStatus.ANSWERED:
            raise ValueError("Action plan requires an answered questionnaire")
        action_plan_id = await self.ensure_pending(questionnaire)
        payload = self._model_input(action_plan_id, questionnaire)
        input_hash = self._hash(
            {
                "model": self._model_name,
                "prompt_version": ACTION_PLAN_PROMPT_VERSION,
                "schema_version": ACTION_PLAN_SCHEMA_VERSION,
                "payload": payload.model_dump(mode="json"),
            }
        )
        plan = await self._repository.enqueue(
            action_plan_id,
            input_hash=input_hash,
            updated_at=self._clock(),
        )
        return plan.id

    async def get(self, user: UserRecord, action_plan_id: str) -> ActionPlanRecord:
        await self._repository.ensure_ready()
        plan = await self._repository.get(action_plan_id)
        if plan is None or not await self._is_authorized(user, plan):
            raise ActionPlanNotFoundError
        return plan

    async def decide(
        self,
        user: UserRecord,
        action_plan_id: str,
        *,
        decision: ActionPlanDecision,
        comment: str | None,
    ) -> ActionPlanRecord:
        await self.get(user, action_plan_id)
        plan = await self._repository.decide(
            action_plan_id,
            manager_id=user.id,
            accept=decision is ActionPlanDecision.ACCEPT,
            comment=comment,
            updated_at=self._clock(),
        )
        if plan.state is ActionPlanState.REJECTED and self._chat_session_coordinator is not None:
            await self._close_chat_safely(plan, reason=ChatCloseReason.PLAN_REJECTED)
        return plan

    async def complete_step(
        self,
        user: UserRecord,
        action_plan_id: str,
        step_id: str,
    ) -> ActionPlanRecord:
        await self.get(user, action_plan_id)
        plan = await self._repository.complete_step(
            action_plan_id,
            manager_id=user.id,
            step_id=step_id,
            updated_at=self._clock(),
        )
        if (
            plan.state is ActionPlanState.AWAITING_EVIDENCE
            and self._chat_session_coordinator is not None
        ):
            await self._close_chat_safely(plan, reason=ChatCloseReason.STEPS_COMPLETED)
        return plan

    async def _close_chat_safely(
        self,
        plan: ActionPlanRecord,
        *,
        reason: ChatCloseReason,
    ) -> None:
        if self._chat_session_coordinator is None:
            return
        try:
            await self._chat_session_coordinator.close_for_plan(plan, reason=reason)
        except Exception:
            logger.error(
                "chat session close persistence failed",
                extra={"action_plan_id": plan.id, "close_reason": reason.value},
            )

    async def process_next(self) -> ActionPlanRecord | None:
        """Claim and process one job; callers decide whether to poll again."""

        await self._repository.ensure_ready()
        await self._questionnaire_repository.ensure_ready()
        await self._ai_repository.ensure_ready()
        now = self._clock()
        job = await self._repository.claim_next(
            now=now,
            lease_until=now + timedelta(seconds=self._job_lease_seconds),
        )
        if job is None:
            return None
        plan = await self._repository.get(job.action_plan_id)
        if plan is None:
            await self._repository.mark_generation_failed(
                job.id,
                error_code="ACTION_PLAN_NOT_FOUND",
                ai_run_ids=[],
                updated_at=self._clock(),
            )
            return None
        questionnaire = await self._questionnaire_repository.get(plan.questionnaire_id)
        if questionnaire is None or questionnaire.status is not QuestionnaireStatus.ANSWERED:
            await self._repository.mark_generation_failed(
                job.id,
                error_code="QUESTIONNAIRE_NOT_READY",
                ai_run_ids=[],
                updated_at=self._clock(),
            )
            return None
        payload = self._model_input(plan.id, questionnaire)
        ai_run_ids: list[str] = []
        for attempt in range(1, _MAX_STRUCTURED_ATTEMPTS + 1):
            repair = attempt == _MAX_STRUCTURED_ATTEMPTS
            prompt_version = (
                ACTION_PLAN_REPAIR_PROMPT_VERSION if repair else ACTION_PLAN_PROMPT_VERSION
            )
            run = await self._ai_repository.create_or_get(
                purpose=AiPurpose.ACTION_PLAN_GENERATION,
                resource_id=plan.id,
                model=self._model_name,
                prompt_version=prompt_version,
                schema_version=ACTION_PLAN_SCHEMA_VERSION,
                source_ids=self._authorized_source_ids(questionnaire),
                input_hash=self._attempt_hash(payload, attempt),
                created_at=self._clock(),
            )
            ai_run_ids.append(run.id)
            if run.status is AiRunStatus.COMPLETED:
                if isinstance(run.output, ActionPlanModelOutput):
                    try:
                        self._validate_output(run.output, payload)
                    except ActionPlanModelContractError:
                        if repair:
                            break
                        continue
                    return await self._repository.mark_generated(
                        job.id,
                        output=run.output,
                        ai_run_ids=ai_run_ids,
                        updated_at=self._clock(),
                    )
                if repair:
                    break
                continue
            if run.status is AiRunStatus.FAILED and run.attempts >= 1:
                if repair:
                    break
                continue
            if run.status is AiRunStatus.RUNNING:
                await self._repository.mark_generation_failed(
                    job.id,
                    error_code="AI_RUN_ALREADY_RUNNING",
                    ai_run_ids=ai_run_ids,
                    updated_at=self._clock(),
                )
                return None
            running = await self._ai_repository.mark_running(run.id, started_at=self._clock())
            try:
                result = await self._model.generate(
                    payload,
                    ai_run_id=running.id,
                    repair=repair,
                )
                self._validate_output(result.output, payload)
            except ActionPlanModelContractError:
                await self._ai_repository.mark_failed(
                    running.id,
                    error_code="MODEL_CONTRACT_ERROR",
                    completed_at=self._clock(),
                )
                if repair:
                    break
                continue
            except ActionPlanModelUnavailableError:
                await self._ai_repository.mark_failed(
                    running.id,
                    error_code="MODEL_UNAVAILABLE",
                    completed_at=self._clock(),
                )
                await self._repository.mark_generation_failed(
                    job.id,
                    error_code="MODEL_UNAVAILABLE",
                    ai_run_ids=ai_run_ids,
                    updated_at=self._clock(),
                )
                return None
            except Exception:
                await self._ai_repository.mark_failed(
                    running.id,
                    error_code="INTERNAL_AI_ERROR",
                    completed_at=self._clock(),
                )
                await self._repository.mark_generation_failed(
                    job.id,
                    error_code="INTERNAL_AI_ERROR",
                    ai_run_ids=ai_run_ids,
                    updated_at=self._clock(),
                )
                return None
            completed = await self._ai_repository.mark_completed(
                running.id,
                result=result,
                completed_at=self._clock(),
            )
            if not isinstance(completed.output, ActionPlanModelOutput):
                break
            return await self._repository.mark_generated(
                job.id,
                output=completed.output,
                ai_run_ids=ai_run_ids,
                updated_at=self._clock(),
            )
        await self._repository.mark_generation_failed(
            job.id,
            error_code="MODEL_CONTRACT_ERROR",
            ai_run_ids=ai_run_ids,
            updated_at=self._clock(),
        )
        return None

    async def _is_authorized(self, user: UserRecord, plan: ActionPlanRecord) -> bool:
        if plan.manager_id != user.id or not user.jurisdiction_confirmed:
            return False
        questionnaire = await self._questionnaire_repository.get(plan.questionnaire_id)
        if questionnaire is None:
            return False
        return (
            questionnaire.manager_id == user.id
            and questionnaire.context.jurisdiction_city == user.jurisdiction.city
            and questionnaire.context.jurisdiction_state == user.jurisdiction.state
            and questionnaire.context.sector is user.sector
        )

    @staticmethod
    def _model_input(
        action_plan_id: str,
        questionnaire: QuestionnaireRecord,
    ) -> ActionPlanModelInput:
        return ActionPlanModelInput(
            action_plan_id=action_plan_id,
            questionnaire_id=questionnaire.id,
            problem_id=questionnaire.problem_id,
            context=questionnaire.context,
            questions=questionnaire.questions,
            answers=questionnaire.answers,
        )

    @classmethod
    def _validate_output(
        cls,
        output: ActionPlanModelOutput,
        payload: ActionPlanModelInput,
    ) -> None:
        if (
            output.action_plan_id != payload.action_plan_id
            or output.questionnaire_id != payload.questionnaire_id
            or output.problem_id != payload.problem_id
        ):
            raise ActionPlanModelContractError("Action-plan identity mismatch")
        authorized = set(cls._source_ids_from_context(payload))
        referenced = set(output.source_ids)
        for step in output.steps:
            referenced.update(step.source_ids)
        if not referenced.issubset(authorized):
            raise ActionPlanModelContractError("Action plan referenced an unauthorized source")
        text_values = [output.objective, output.rationale, *output.assumptions]
        for step in output.steps:
            text_values.extend(
                [
                    step.title,
                    step.description,
                    step.suggested_responsible_role,
                    step.relative_deadline,
                    *step.risks,
                    *step.resources,
                    step.execution_indicator,
                    step.outcome_indicator,
                ]
            )
        if any(contains_obvious_pii(value) or contains_url(value) for value in text_values):
            raise ActionPlanModelContractError("Action plan contains unsafe content")

    @staticmethod
    def _authorized_source_ids(questionnaire: QuestionnaireRecord) -> list[str]:
        return ActionPlanService._source_ids_from_context(
            ActionPlanModelInput(
                action_plan_id="authorization-only",
                questionnaire_id=questionnaire.id,
                problem_id=questionnaire.problem_id,
                context=questionnaire.context,
                questions=questionnaire.questions,
                answers=questionnaire.answers,
            )
        )

    @staticmethod
    def _source_ids_from_context(payload: ActionPlanModelInput) -> list[str]:
        values = [payload.context.source_id]
        for criterion in payload.context.criteria:
            values.extend(criterion.source_ids)
        return list(dict.fromkeys(values))

    @staticmethod
    def _hash(value: object) -> str:
        serialized = json.dumps(value, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
        return hashlib.sha256(serialized.encode()).hexdigest()

    @classmethod
    def _attempt_hash(cls, payload: ActionPlanModelInput, attempt: int) -> str:
        return cls._hash(
            {
                "payload": payload.model_dump(mode="json"),
                "attempt": attempt,
                "prompt_version": (
                    ACTION_PLAN_REPAIR_PROMPT_VERSION
                    if attempt == _MAX_STRUCTURED_ATTEMPTS
                    else ACTION_PLAN_PROMPT_VERSION
                ),
            }
        )
