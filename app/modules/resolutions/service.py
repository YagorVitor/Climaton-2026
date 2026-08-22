"""Authorized resolution submission and recoverable report generation."""

import hashlib
import json
import logging
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

from app.integrations.openai.reports import (
    ResolutionReportModel,
    ResolutionReportModelContractError,
    ResolutionReportModelUnavailableError,
)
from app.modules.action_plans.models import ActionPlanRecord, ActionPlanState
from app.modules.action_plans.repository import ActionPlanRepository
from app.modules.action_plans.service import ActionPlanService, ChatSessionCoordinator
from app.modules.ai.guardrails import (
    contains_high_risk_instruction,
    contains_obvious_pii,
    contains_url,
)
from app.modules.ai.models import AiPurpose, AiRunStatus
from app.modules.ai.prompts import (
    RESOLUTION_REPORT_DISCLAIMER,
    RESOLUTION_REPORT_PROMPT_VERSION,
    RESOLUTION_REPORT_REPAIR_PROMPT_VERSION,
    RESOLUTION_REPORT_SCHEMA_VERSION,
)
from app.modules.ai.repository import AiRunRepository
from app.modules.auth.models import UserRecord
from app.modules.chat.models import ChatCloseReason, ChatHistoryItem, ChatMessageRecord
from app.modules.chat.repository import ChatRepository
from app.modules.questionnaires.models import QuestionnaireRecord, QuestionnaireStatus
from app.modules.questionnaires.repository import QuestionnaireRepository
from app.modules.resolutions.errors import (
    ResolutionInvalidStateError,
    ResolutionNotFoundError,
    ResolutionUnsafeContentError,
)
from app.modules.resolutions.models import (
    OfficialReferenceType,
    ResolutionPlanSnapshot,
    ResolutionRecord,
    ResolutionReportInput,
    ResolutionReportOutput,
    ResolutionStatement,
)
from app.modules.resolutions.repository import ResolutionRepository

_MAX_STRUCTURED_ATTEMPTS = 2
logger = logging.getLogger(__name__)


class ResolutionService:
    def __init__(
        self,
        *,
        repository: ResolutionRepository,
        action_plan_repository: ActionPlanRepository,
        action_plan_service: ActionPlanService,
        questionnaire_repository: QuestionnaireRepository,
        chat_repository: ChatRepository,
        ai_repository: AiRunRepository,
        model: ResolutionReportModel,
        model_name: str,
        job_lease_seconds: int,
        chat_transcript_message_limit: int,
        chat_session_coordinator: ChatSessionCoordinator | None = None,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self._repository = repository
        self._action_plan_repository = action_plan_repository
        self._action_plan_service = action_plan_service
        self._questionnaire_repository = questionnaire_repository
        self._chat_repository = chat_repository
        self._ai_repository = ai_repository
        self._model = model
        self._model_name = model_name
        self._job_lease_seconds = job_lease_seconds
        self._chat_transcript_message_limit = chat_transcript_message_limit
        self._chat_session_coordinator = chat_session_coordinator
        self._clock = clock or (lambda: datetime.now(UTC))

    async def submit(
        self,
        user: UserRecord,
        action_plan_id: str,
        *,
        statement: ResolutionStatement,
        idempotency_key: str,
    ) -> ResolutionRecord:
        await self._ensure_dependencies()
        plan = await self._action_plan_service.get(user, action_plan_id)
        if plan.state not in {
            ActionPlanState.AWAITING_EVIDENCE,
            ActionPlanState.COMPLETED_REPORTED,
        }:
            raise ResolutionInvalidStateError
        if plan.total_steps == 0 or plan.completed_steps != plan.total_steps:
            raise ResolutionInvalidStateError
        self._validate_statement(statement)
        input_hash = self._hash(
            {
                "action_plan_id": plan.id,
                "statement": statement.model_dump(mode="json"),
                "model": self._model_name,
                "prompt_version": RESOLUTION_REPORT_PROMPT_VERSION,
                "schema_version": RESOLUTION_REPORT_SCHEMA_VERSION,
            }
        )
        session = await self._chat_repository.get_by_plan(plan.id)
        reservation = await self._repository.reserve(
            plan=plan,
            chat_session_id=session.id if session is not None else None,
            statement=statement,
            input_hash=input_hash,
            idempotency_key_hash=self._hash_text(idempotency_key),
            model=self._model_name,
            prompt_version=RESOLUTION_REPORT_PROMPT_VERSION,
            schema_version=RESOLUTION_REPORT_SCHEMA_VERSION,
            report_disclaimer=RESOLUTION_REPORT_DISCLAIMER,
            created_at=self._clock(),
        )
        updated_plan = await self._action_plan_repository.mark_completion_reported(
            plan.id,
            manager_id=user.id,
            resolution_id=reservation.resolution.id,
            updated_at=self._clock(),
        )
        if self._chat_session_coordinator is not None:
            await self._close_chat_safely(updated_plan)
        return reservation.resolution

    async def _close_chat_safely(self, plan: ActionPlanRecord) -> None:
        if self._chat_session_coordinator is None:
            return
        try:
            await self._chat_session_coordinator.close_for_plan(
                plan,
                reason=ChatCloseReason.RESOLUTION_REPORTED,
            )
        except Exception:
            logger.error(
                "chat session close after resolution failed",
                extra={"action_plan_id": plan.id},
            )

    async def get_for_plan(self, user: UserRecord, action_plan_id: str) -> ResolutionRecord:
        await self._repository.ensure_ready()
        await self._action_plan_service.get(user, action_plan_id)
        resolution = await self._repository.get_by_plan(action_plan_id)
        if resolution is None or resolution.manager_id != user.id:
            raise ResolutionNotFoundError
        return resolution

    async def process_next(self) -> ResolutionRecord | None:
        await self._ensure_dependencies()
        now = self._clock()
        job = await self._repository.claim_next(
            now=now,
            lease_until=now + timedelta(seconds=self._job_lease_seconds),
        )
        if job is None:
            return None
        resolution = await self._repository.get(job.resolution_id)
        if resolution is None:
            await self._repository.mark_report_failed(
                job.id,
                error_code="RESOLUTION_NOT_FOUND",
                ai_run_ids=[],
                updated_at=self._clock(),
            )
            return None
        plan = await self._action_plan_repository.get(resolution.action_plan_id)
        questionnaire = await self._questionnaire_repository.get(resolution.questionnaire_id)
        if not self._context_is_ready(resolution, plan, questionnaire):
            await self._repository.mark_report_failed(
                job.id,
                error_code="REPORT_CONTEXT_NOT_READY",
                ai_run_ids=[],
                updated_at=self._clock(),
            )
            return None
        assert plan is not None
        assert questionnaire is not None
        session = await self._chat_repository.get_by_plan(plan.id)
        messages = (
            await self._chat_repository.recent_messages(
                session.id,
                limit=self._chat_transcript_message_limit,
            )
            if session is not None
            else []
        )
        payload = self._model_input(
            resolution=resolution,
            plan=plan,
            questionnaire=questionnaire,
            messages=messages,
        )
        ai_run_ids: list[str] = []
        for attempt in range(1, _MAX_STRUCTURED_ATTEMPTS + 1):
            repair = attempt == _MAX_STRUCTURED_ATTEMPTS
            prompt_version = (
                RESOLUTION_REPORT_REPAIR_PROMPT_VERSION
                if repair
                else RESOLUTION_REPORT_PROMPT_VERSION
            )
            run = await self._ai_repository.create_or_get(
                purpose=AiPurpose.RESOLUTION_REPORT,
                resource_id=resolution.id,
                model=self._model_name,
                prompt_version=prompt_version,
                schema_version=RESOLUTION_REPORT_SCHEMA_VERSION,
                source_ids=payload.allowed_source_ids,
                input_hash=self._attempt_hash(payload, attempt),
                created_at=self._clock(),
            )
            ai_run_ids.append(run.id)
            if run.status is AiRunStatus.COMPLETED:
                if isinstance(run.output, ResolutionReportOutput):
                    try:
                        self._validate_output(run.output, payload)
                    except ResolutionReportModelContractError:
                        if repair:
                            break
                        continue
                    return await self._repository.mark_report_generated(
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
                await self._repository.mark_report_failed(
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
                    safety_identifier=self._safety_identifier(resolution.manager_id),
                    repair=repair,
                )
                self._validate_output(result.output, payload)
            except ResolutionReportModelContractError:
                await self._ai_repository.mark_failed(
                    running.id,
                    error_code="MODEL_CONTRACT_ERROR",
                    completed_at=self._clock(),
                )
                if repair:
                    break
                continue
            except ResolutionReportModelUnavailableError:
                await self._ai_repository.mark_failed(
                    running.id,
                    error_code="MODEL_UNAVAILABLE",
                    completed_at=self._clock(),
                )
                await self._repository.mark_report_failed(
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
                await self._repository.mark_report_failed(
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
            if not isinstance(completed.output, ResolutionReportOutput):
                break
            return await self._repository.mark_report_generated(
                job.id,
                output=completed.output,
                ai_run_ids=ai_run_ids,
                updated_at=self._clock(),
            )
        await self._repository.mark_report_failed(
            job.id,
            error_code="MODEL_CONTRACT_ERROR",
            ai_run_ids=ai_run_ids,
            updated_at=self._clock(),
        )
        return None

    async def _ensure_dependencies(self) -> None:
        await self._repository.ensure_ready()
        await self._action_plan_repository.ensure_ready()
        await self._questionnaire_repository.ensure_ready()
        await self._chat_repository.ensure_ready()
        await self._ai_repository.ensure_ready()

    @staticmethod
    def _context_is_ready(
        resolution: ResolutionRecord,
        plan: ActionPlanRecord | None,
        questionnaire: QuestionnaireRecord | None,
    ) -> bool:
        return bool(
            plan is not None
            and questionnaire is not None
            and plan.state is ActionPlanState.COMPLETED_REPORTED
            and plan.resolution_id == resolution.id
            and plan.completed_steps == plan.total_steps
            and plan.total_steps > 0
            and plan.objective
            and plan.rationale
            and questionnaire.status is QuestionnaireStatus.ANSWERED
        )

    @classmethod
    def _model_input(
        cls,
        *,
        resolution: ResolutionRecord,
        plan: ActionPlanRecord,
        questionnaire: QuestionnaireRecord,
        messages: list[ChatMessageRecord],
    ) -> ResolutionReportInput:
        source_ids = cls._authorized_source_ids(plan, questionnaire)
        return ResolutionReportInput(
            resolution_id=resolution.id,
            action_plan_id=plan.id,
            questionnaire_id=questionnaire.id,
            problem_id=plan.problem_id,
            context=questionnaire.context,
            questions=questionnaire.questions,
            answers=questionnaire.answers,
            plan=ResolutionPlanSnapshot(
                objective=plan.objective or "",
                rationale=plan.rationale or "",
                assumptions=plan.assumptions,
                source_ids=plan.source_ids,
                steps=plan.steps,
            ),
            chat_history=[
                ChatHistoryItem(role=message.role, content=message.content) for message in messages
            ],
            statement=resolution.statement,
            allowed_source_ids=source_ids,
        )

    @staticmethod
    def _authorized_source_ids(
        plan: ActionPlanRecord,
        questionnaire: QuestionnaireRecord,
    ) -> list[str]:
        source_ids = [questionnaire.context.source_id]
        for criterion in questionnaire.context.criteria:
            source_ids.extend(criterion.source_ids)
        source_ids.extend(plan.source_ids)
        return list(dict.fromkeys(source_ids))

    @staticmethod
    def _validate_statement(statement: ResolutionStatement) -> None:
        text_fields = [statement.responsible_agency_name, statement.completion_description]
        if statement.official_reference_type is OfficialReferenceType.IDENTIFIER:
            text_fields.append(statement.official_document_reference)
        if any(
            contains_obvious_pii(value) or contains_high_risk_instruction(value)
            for value in text_fields
        ):
            raise ResolutionUnsafeContentError

    @staticmethod
    def _validate_output(
        output: ResolutionReportOutput,
        payload: ResolutionReportInput,
    ) -> None:
        if (
            output.resolution_id != payload.resolution_id
            or output.action_plan_id != payload.action_plan_id
            or output.problem_id != payload.problem_id
        ):
            raise ResolutionReportModelContractError("Resolution report identity mismatch")
        if not set(output.source_ids).issubset(payload.allowed_source_ids):
            raise ResolutionReportModelContractError(
                "Resolution report referenced an unauthorized source"
            )
        text_values = [
            output.title,
            output.executive_summary,
            output.problem_context,
            *output.actions_reported,
            *output.outcomes_reported,
            *output.pending_verifications,
        ]
        if any(
            contains_obvious_pii(value)
            or contains_url(value)
            or contains_high_risk_instruction(value)
            for value in text_values
        ):
            raise ResolutionReportModelContractError("Resolution report contains unsafe content")

    @classmethod
    def _attempt_hash(cls, payload: ResolutionReportInput, attempt: int) -> str:
        return cls._hash(
            {
                "payload": payload.model_dump(mode="json"),
                "attempt": attempt,
                "prompt_version": (
                    RESOLUTION_REPORT_REPAIR_PROMPT_VERSION
                    if attempt == _MAX_STRUCTURED_ATTEMPTS
                    else RESOLUTION_REPORT_PROMPT_VERSION
                ),
                "schema_version": RESOLUTION_REPORT_SCHEMA_VERSION,
            }
        )

    @staticmethod
    def _hash(value: object) -> str:
        serialized = json.dumps(value, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
        return hashlib.sha256(serialized.encode()).hexdigest()

    @staticmethod
    def _hash_text(value: str) -> str:
        return hashlib.sha256(value.encode()).hexdigest()

    @staticmethod
    def _safety_identifier(manager_id: str) -> str:
        return hashlib.sha256(f"climaton-resolution-report:{manager_id}".encode()).hexdigest()
