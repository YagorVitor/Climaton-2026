"""Authorized, idempotent questionnaire generation and deterministic answer validation."""

import hashlib
import json
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Protocol

from app.integrations.openai.questionnaires import (
    QuestionnaireModel,
    QuestionnaireModelContractError,
    QuestionnaireModelUnavailableError,
)
from app.modules.ai.guardrails import contains_obvious_pii, contains_url
from app.modules.ai.models import AiPurpose, AiRunStatus
from app.modules.ai.prompts import (
    QUESTIONNAIRE_PROMPT_VERSION,
    QUESTIONNAIRE_REPAIR_PROMPT_VERSION,
    QUESTIONNAIRE_SCHEMA_VERSION,
)
from app.modules.ai.repository import AiRunRepository
from app.modules.auth.models import UserRecord
from app.modules.problems.models import SelectedProblemContext
from app.modules.problems.service import ProblemService
from app.modules.questionnaires.errors import (
    QuestionnaireAnswerInvalidError,
    QuestionnaireGenerationUnavailableError,
    QuestionnaireInProgressError,
    QuestionnaireInvalidStateError,
    QuestionnaireNotFoundError,
    QuestionnaireUnsafeContextError,
)
from app.modules.questionnaires.models import (
    QuestionnaireAnswers,
    QuestionnaireContextSnapshot,
    QuestionnaireCriterionSnapshot,
    QuestionnaireModelInput,
    QuestionnaireModelOutput,
    QuestionnaireRecord,
    QuestionnaireStatus,
)
from app.modules.questionnaires.repository import QuestionnaireRepository

_MAX_GENERATION_ATTEMPTS = 2


class ActionPlanCoordinator(Protocol):
    async def ensure_pending(self, questionnaire: QuestionnaireRecord) -> str: ...

    async def enqueue_for_questionnaire(self, questionnaire: QuestionnaireRecord) -> str: ...


class QuestionnaireService:
    def __init__(
        self,
        *,
        repository: QuestionnaireRepository,
        ai_repository: AiRunRepository,
        problem_service: ProblemService,
        model: QuestionnaireModel,
        model_name: str,
        action_plan_coordinator: ActionPlanCoordinator | None = None,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self._repository = repository
        self._ai_repository = ai_repository
        self._problem_service = problem_service
        self._model = model
        self._model_name = model_name
        self._action_plan_coordinator = action_plan_coordinator
        self._clock = clock or (lambda: datetime.now(UTC))

    async def create(
        self,
        user: UserRecord,
        problem_id: str,
        *,
        idempotency_key: str,
    ) -> QuestionnaireRecord:
        selected = await self._problem_service.selected_context(user, problem_id)
        snapshot = self._snapshot(selected)
        self._reject_obvious_pii_in_context(snapshot)
        context_hash = self._hash(
            {
                "model": self._model_name,
                "prompt_version": QUESTIONNAIRE_PROMPT_VERSION,
                "schema_version": QUESTIONNAIRE_SCHEMA_VERSION,
                "context": snapshot.model_dump(mode="json"),
            }
        )
        await self._repository.ensure_ready()
        await self._ai_repository.ensure_ready()
        reservation = await self._repository.reserve(
            manager_id=user.id,
            problem_id=problem_id,
            prioritization_run_id=selected.run.id,
            context_hash=context_hash,
            idempotency_key_hash=self._hash_text(idempotency_key),
            context=snapshot,
            model=self._model_name,
            prompt_version=QUESTIONNAIRE_PROMPT_VERSION,
            schema_version=QUESTIONNAIRE_SCHEMA_VERSION,
            created_at=self._clock(),
        )
        questionnaire = reservation.questionnaire
        if not reservation.created:
            if questionnaire.status in {QuestionnaireStatus.READY, QuestionnaireStatus.ANSWERED}:
                return await self._ensure_action_plan(questionnaire)
            if questionnaire.status is QuestionnaireStatus.GENERATING:
                raise QuestionnaireInProgressError
            raise QuestionnaireGenerationUnavailableError

        payload = QuestionnaireModelInput(
            questionnaire_id=questionnaire.id,
            context=snapshot,
        )
        ai_run_ids: list[str] = []
        for attempt in range(1, _MAX_GENERATION_ATTEMPTS + 1):
            repair = attempt == _MAX_GENERATION_ATTEMPTS
            prompt_version = (
                QUESTIONNAIRE_REPAIR_PROMPT_VERSION if repair else QUESTIONNAIRE_PROMPT_VERSION
            )
            run = await self._ai_repository.create_or_get(
                purpose=AiPurpose.QUESTIONNAIRE_GENERATION,
                resource_id=questionnaire.id,
                model=self._model_name,
                prompt_version=prompt_version,
                schema_version=QUESTIONNAIRE_SCHEMA_VERSION,
                source_ids=self._source_ids(snapshot),
                input_hash=self._attempt_hash(payload, attempt=attempt),
                created_at=self._clock(),
            )
            ai_run_ids.append(run.id)
            if run.status is AiRunStatus.COMPLETED:
                if not isinstance(run.output, QuestionnaireModelOutput):
                    await self._fail_questionnaire(
                        questionnaire.id,
                        ai_run_ids,
                        error_code="AI_RUN_OUTPUT_MISSING",
                    )
                    raise QuestionnaireGenerationUnavailableError
                self._validate_output(run.output, payload)
                ready = await self._repository.mark_ready(
                    questionnaire.id,
                    output=run.output,
                    ai_run_ids=ai_run_ids,
                    updated_at=self._clock(),
                )
                return await self._ensure_action_plan(ready)
            if run.status is AiRunStatus.RUNNING:
                raise QuestionnaireInProgressError
            if run.status is AiRunStatus.FAILED and run.attempts >= 1:
                if repair:
                    break
                continue

            running = await self._ai_repository.mark_running(run.id, started_at=self._clock())
            try:
                result = await self._model.generate(
                    payload,
                    ai_run_id=running.id,
                    repair=repair,
                )
                self._validate_output(result.output, payload)
            except QuestionnaireModelContractError:
                await self._ai_repository.mark_failed(
                    running.id,
                    error_code="MODEL_CONTRACT_ERROR",
                    completed_at=self._clock(),
                )
                if repair:
                    break
                continue
            except QuestionnaireModelUnavailableError:
                await self._ai_repository.mark_failed(
                    running.id,
                    error_code="MODEL_UNAVAILABLE",
                    completed_at=self._clock(),
                )
                await self._fail_questionnaire(
                    questionnaire.id,
                    ai_run_ids,
                    error_code="MODEL_UNAVAILABLE",
                )
                raise QuestionnaireGenerationUnavailableError from None
            except Exception:
                await self._ai_repository.mark_failed(
                    running.id,
                    error_code="INTERNAL_AI_ERROR",
                    completed_at=self._clock(),
                )
                await self._fail_questionnaire(
                    questionnaire.id,
                    ai_run_ids,
                    error_code="INTERNAL_AI_ERROR",
                )
                raise QuestionnaireGenerationUnavailableError from None
            completed = await self._ai_repository.mark_completed(
                running.id,
                result=result,
                completed_at=self._clock(),
            )
            if not isinstance(completed.output, QuestionnaireModelOutput):
                await self._fail_questionnaire(
                    questionnaire.id,
                    ai_run_ids,
                    error_code="AI_RUN_OUTPUT_MISSING",
                )
                raise QuestionnaireGenerationUnavailableError
            ready = await self._repository.mark_ready(
                questionnaire.id,
                output=completed.output,
                ai_run_ids=ai_run_ids,
                updated_at=self._clock(),
            )
            return await self._ensure_action_plan(ready)

        await self._fail_questionnaire(
            questionnaire.id,
            ai_run_ids,
            error_code="MODEL_CONTRACT_ERROR",
        )
        raise QuestionnaireGenerationUnavailableError

    async def submit_answers(
        self,
        user: UserRecord,
        questionnaire_id: str,
        payload: QuestionnaireAnswers,
        *,
        idempotency_key: str,
    ) -> QuestionnaireRecord:
        await self._repository.ensure_ready()
        questionnaire = await self._repository.get(questionnaire_id)
        if questionnaire is None or questionnaire.manager_id != user.id:
            raise QuestionnaireNotFoundError
        if not user.jurisdiction_confirmed:
            raise QuestionnaireNotFoundError
        context = questionnaire.context
        if (
            context.jurisdiction_city != user.jurisdiction.city
            or context.jurisdiction_state != user.jurisdiction.state
            or context.sector is not user.sector
        ):
            raise QuestionnaireNotFoundError
        if questionnaire.status not in {QuestionnaireStatus.READY, QuestionnaireStatus.ANSWERED}:
            raise QuestionnaireInvalidStateError
        self._validate_answers(questionnaire, payload)
        answers_hash = self._hash(payload.model_dump(mode="json"))
        answered = await self._repository.submit_answers(
            questionnaire.id,
            answers=payload.answers,
            answers_hash=answers_hash,
            idempotency_key_hash=self._hash_text(idempotency_key),
            answered_at=self._clock(),
        )
        if self._action_plan_coordinator is None:
            return answered
        action_plan_id = await self._action_plan_coordinator.enqueue_for_questionnaire(answered)
        return await self._repository.link_action_plan(
            answered.id,
            action_plan_id=action_plan_id,
            updated_at=self._clock(),
        )

    async def _ensure_action_plan(self, questionnaire: QuestionnaireRecord) -> QuestionnaireRecord:
        if self._action_plan_coordinator is None:
            return questionnaire
        action_plan_id = await self._action_plan_coordinator.ensure_pending(questionnaire)
        return await self._repository.link_action_plan(
            questionnaire.id,
            action_plan_id=action_plan_id,
            updated_at=self._clock(),
        )

    async def _fail_questionnaire(
        self,
        questionnaire_id: str,
        ai_run_ids: list[str],
        *,
        error_code: str,
    ) -> None:
        await self._repository.mark_failed(
            questionnaire_id,
            ai_run_ids=ai_run_ids,
            error_code=error_code,
            updated_at=self._clock(),
        )

    @staticmethod
    def _snapshot(selected: SelectedProblemContext) -> QuestionnaireContextSnapshot:
        run = selected.run
        result = selected.result
        problem = selected.problem
        if (
            run.rubric_version is None
            or run.band_rules is None
            or result.priority_score is None
            or result.priority_band is None
            or result.rank is None
        ):
            raise QuestionnaireInvalidStateError
        criteria: list[QuestionnaireCriterionSnapshot] = []
        for item in result.criteria:
            if item.explanation is None or (
                item.score is None and run.weights_version != "governance-gap-v1"
            ):
                raise QuestionnaireInvalidStateError
            criteria.append(
                QuestionnaireCriterionSnapshot(
                    criterion=item.criterion,
                    score=item.score,
                    explanation=item.explanation,
                    source_ids=item.source_ids,
                    confidence=item.confidence,
                )
            )
        return QuestionnaireContextSnapshot(
            prioritization_run_id=run.id,
            prioritization_run_version=run.run_version,
            prioritization_input_hash=run.input_hash,
            rubric_version=run.rubric_version,
            weights_version=run.weights_version,
            priority_band_rules_version=run.band_rules.version,
            problem_id=problem.id,
            sector=run.sector,
            jurisdiction_city=run.jurisdiction.city,
            jurisdiction_state=run.jurisdiction.state,
            axis_name=problem.axis_name,
            component_identifier=problem.component_identifier,
            item_identifier=problem.item_identifier,
            description=problem.source_description,
            source_region_name=problem.jurisdiction.entity_name,
            source_region_type=problem.jurisdiction.entity_type,
            maturity_status=problem.maturity_status.value,
            rank=result.rank,
            priority_score=result.priority_score,
            priority_band=result.priority_band,
            coverage=result.coverage,
            confidence=result.confidence,
            criteria=criteria,
            source_id=problem.source.climate_assessment_id,
            source_type=problem.source.source_type,
            source_version=problem.source.assessment_version,
        )

    @classmethod
    def _reject_obvious_pii_in_context(cls, snapshot: QuestionnaireContextSnapshot) -> None:
        values = [snapshot.description, *(item.explanation for item in snapshot.criteria)]
        if any(contains_obvious_pii(value) for value in values):
            raise QuestionnaireUnsafeContextError

    @classmethod
    def _validate_output(
        cls,
        output: QuestionnaireModelOutput,
        payload: QuestionnaireModelInput,
    ) -> None:
        if (
            output.questionnaire_id != payload.questionnaire_id
            or output.problem_id != payload.context.problem_id
        ):
            raise QuestionnaireModelContractError("Model changed an authorized identifier")
        generated_text = [
            text
            for question in output.questions
            for text in [question.text, *(option.label for option in question.options)]
        ]
        if any(contains_obvious_pii(value) or contains_url(value) for value in generated_text):
            raise QuestionnaireModelContractError("Model output violated privacy guardrails")

    @staticmethod
    def _validate_answers(
        questionnaire: QuestionnaireRecord,
        payload: QuestionnaireAnswers,
    ) -> None:
        available = {
            question.id: {option.id for option in question.options}
            for question in questionnaire.questions
        }
        submitted = {answer.question_id: answer.option_id for answer in payload.answers}
        if set(submitted) != set(available):
            raise QuestionnaireAnswerInvalidError
        if any(
            option_id not in available[question_id] for question_id, option_id in submitted.items()
        ):
            raise QuestionnaireAnswerInvalidError

    @staticmethod
    def _source_ids(snapshot: QuestionnaireContextSnapshot) -> list[str]:
        return sorted(
            {
                snapshot.source_id,
                *(source_id for item in snapshot.criteria for source_id in item.source_ids),
            }
        )

    @classmethod
    def _contains_pii(cls, value: str) -> bool:
        return contains_obvious_pii(value)

    def _attempt_hash(self, payload: QuestionnaireModelInput, *, attempt: int) -> str:
        return self._hash(
            {
                "model": self._model_name,
                "prompt_version": (
                    QUESTIONNAIRE_REPAIR_PROMPT_VERSION
                    if attempt == _MAX_GENERATION_ATTEMPTS
                    else QUESTIONNAIRE_PROMPT_VERSION
                ),
                "schema_version": QUESTIONNAIRE_SCHEMA_VERSION,
                "attempt": attempt,
                "payload": payload.model_dump(mode="json"),
            }
        )

    @staticmethod
    def _hash(value: object) -> str:
        canonical = json.dumps(
            value,
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        )
        return QuestionnaireService._hash_text(canonical)

    @staticmethod
    def _hash_text(value: str) -> str:
        return hashlib.sha256(value.encode("utf-8")).hexdigest()
