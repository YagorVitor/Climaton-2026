"""Evidence-bound model orchestration feeding the deterministic calculator."""

import hashlib
import json
from collections.abc import Callable, Mapping
from datetime import UTC, datetime
from decimal import Decimal

from app.integrations.openai.responses import (
    DiagnosticModel,
    DiagnosticModelContractError,
    DiagnosticModelUnavailableError,
)
from app.modules.ai.errors import (
    AiOrchestrationError,
    AiOutputGuardrailError,
    AiRunExhaustedError,
)
from app.modules.ai.models import AiPurpose, AiRunRecord, AiRunStatus
from app.modules.ai.prompts import DIAGNOSTIC_PROMPT_VERSION, DIAGNOSTIC_SCHEMA_VERSION
from app.modules.ai.repository import AiRunRepository
from app.modules.ai.schemas import (
    DiagnosticEvidence,
    DiagnosticModelInput,
    DiagnosticModelOutput,
    DiagnosticProblemContext,
    DiagnosticRubric,
)
from app.modules.auth.models import Sector
from app.modules.problems.errors import EntityNotFoundError, PrioritizationInputError
from app.modules.problems.models import (
    CriterionAssessment,
    CriterionAuthor,
    PrioritizationRun,
    PrioritizationSpec,
    PriorityBandRules,
    ProblemCriteriaInput,
    ProblemRecord,
)
from app.modules.problems.repository import ProblemRepository
from app.modules.problems.service import ProblemService


class DiagnosticAiService:
    def __init__(
        self,
        *,
        ai_repository: AiRunRepository,
        problem_repository: ProblemRepository,
        problem_service: ProblemService,
        model: DiagnosticModel,
        model_name: str,
        max_run_attempts: int,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self._ai_repository = ai_repository
        self._problem_repository = problem_repository
        self._problem_service = problem_service
        self._model = model
        self._model_name = model_name
        self._max_run_attempts = max_run_attempts
        self._clock = clock or (lambda: datetime.now(UTC))

    async def analyze_problem(
        self,
        *,
        problem: ProblemRecord,
        sector: Sector,
        rubric: DiagnosticRubric,
        evidence: list[DiagnosticEvidence],
    ) -> AiRunRecord:
        payload = DiagnosticModelInput(
            problem=DiagnosticProblemContext(
                problem_id=problem.id,
                sector=sector,
                jurisdiction_city=problem.jurisdiction.city,
                jurisdiction_state=problem.jurisdiction.state,
                axis_name=problem.axis_name,
                component_identifier=problem.component_identifier,
                item_identifier=problem.item_identifier,
                maturity_status=problem.maturity_status.value,
            ),
            rubric=rubric,
            evidence=evidence,
        )
        input_hash = self._input_hash(payload)
        await self._ai_repository.ensure_ready()
        run = await self._ai_repository.create_or_get(
            purpose=AiPurpose.DIAGNOSTIC_SCORING,
            resource_id=problem.id,
            model=self._model_name,
            prompt_version=DIAGNOSTIC_PROMPT_VERSION,
            schema_version=DIAGNOSTIC_SCHEMA_VERSION,
            source_ids=[item.source_id for item in evidence],
            input_hash=input_hash,
            created_at=self._clock(),
        )
        if run.status is AiRunStatus.COMPLETED:
            return run
        if run.status is AiRunStatus.RUNNING:
            raise AiOrchestrationError("AI run is already in progress")
        if run.attempts >= self._max_run_attempts:
            raise AiRunExhaustedError("AI run exhausted its configured attempts")

        running = await self._ai_repository.mark_running(run.id, started_at=self._clock())
        try:
            result = await self._model.analyze(payload, ai_run_id=running.id)
            self._validate_output(result.output, payload)
        except DiagnosticModelContractError as exc:
            await self._ai_repository.mark_failed(
                running.id,
                error_code="MODEL_CONTRACT_ERROR",
                completed_at=self._clock(),
            )
            raise AiOrchestrationError("The model returned an invalid contract") from exc
        except DiagnosticModelUnavailableError as exc:
            await self._ai_repository.mark_failed(
                running.id,
                error_code="MODEL_UNAVAILABLE",
                completed_at=self._clock(),
            )
            raise AiOrchestrationError("The model is temporarily unavailable") from exc
        except AiOutputGuardrailError:
            await self._ai_repository.mark_failed(
                running.id,
                error_code="OUTPUT_GUARDRAIL_REJECTED",
                completed_at=self._clock(),
            )
            raise
        except Exception as exc:
            await self._ai_repository.mark_failed(
                running.id,
                error_code="INTERNAL_AI_ERROR",
                completed_at=self._clock(),
            )
            raise AiOrchestrationError("The AI run failed safely") from exc
        return await self._ai_repository.mark_completed(
            running.id,
            result=result,
            completed_at=self._clock(),
        )

    async def analyze_materialization_and_prioritize(
        self,
        *,
        materialization_run_id: str,
        sector: Sector,
        rubric: DiagnosticRubric,
        evidence_by_problem: Mapping[str, list[DiagnosticEvidence]],
        band_rules: PriorityBandRules,
        run_version: str,
    ) -> PrioritizationRun:
        await self._problem_repository.ensure_ready()
        materialization = await self._problem_repository.get_materialization(materialization_run_id)
        if materialization is None:
            raise EntityNotFoundError
        problems = await self._problem_repository.list_problems_for_materialization(
            materialization.id
        )
        problem_ids = {problem.id for problem in problems}
        if not problems or set(evidence_by_problem) != problem_ids:
            raise PrioritizationInputError(
                "Explicit authorized evidence is required for every materialized candidate."
            )

        criteria_by_problem: list[ProblemCriteriaInput] = []
        for problem in problems:
            run = await self.analyze_problem(
                problem=problem,
                sector=sector,
                rubric=rubric,
                evidence=evidence_by_problem[problem.id],
            )
            if not isinstance(run.output, DiagnosticModelOutput):
                raise AiOrchestrationError("Completed AI run has no structured output")
            criteria_by_problem.append(self._criteria_input(run))

        return await self._problem_service.prioritize(
            PrioritizationSpec(
                materialization_run_id=materialization.id,
                sector=sector,
                rubric_version=rubric.version,
                band_rules=band_rules,
                criteria_by_problem=criteria_by_problem,
                run_version=run_version,
            )
        )

    @staticmethod
    def climate_assessment_evidence(problem: ProblemRecord) -> DiagnosticEvidence:
        return DiagnosticEvidence(
            source_id=problem.source.climate_assessment_id,
            source_type=problem.source.source_type,
            source_version=problem.source.assessment_version,
            content=problem.source_description,
        )

    @staticmethod
    def _criteria_input(run: AiRunRecord) -> ProblemCriteriaInput:
        if not isinstance(run.output, DiagnosticModelOutput):
            raise AiOrchestrationError("Completed AI run has no structured output")
        return ProblemCriteriaInput(
            problem_id=run.output.problem_id,
            criteria=[
                CriterionAssessment(
                    criterion=item.criterion,
                    score=item.score,
                    explanation=item.explanation,
                    source_ids=item.source_ids,
                    author=CriterionAuthor.MODEL,
                    ai_run_id=run.id,
                    confidence=Decimal(str(item.confidence)),
                )
                for item in run.output.criteria
            ],
        )

    @staticmethod
    def _validate_output(output: DiagnosticModelOutput, payload: DiagnosticModelInput) -> None:
        if output.problem_id != payload.problem.problem_id:
            raise AiOutputGuardrailError("Model changed the authorized problem identifier")
        allowed_sources = {item.source_id for item in payload.evidence}
        cited_sources = {
            source_id for criterion in output.criteria for source_id in criterion.source_ids
        }
        if not cited_sources.issubset(allowed_sources):
            raise AiOutputGuardrailError("Model cited a source outside the authorized context")

    def _input_hash(self, payload: DiagnosticModelInput) -> str:
        canonical = json.dumps(
            {
                "model": self._model_name,
                "prompt_version": DIAGNOSTIC_PROMPT_VERSION,
                "schema_version": DIAGNOSTIC_SCHEMA_VERSION,
                "payload": payload.model_dump(mode="json"),
            },
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        )
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()
