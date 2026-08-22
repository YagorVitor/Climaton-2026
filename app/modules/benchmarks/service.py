"""Consent-bound review and AI-classified benchmark similarity."""

import json
from collections.abc import Callable
from datetime import UTC, datetime
from hashlib import sha256
from uuid import uuid4

from app.integrations.openai.benchmarks import (
    BenchmarkSimilarityModel,
    BenchmarkSimilarityModelContractError,
    BenchmarkSimilarityModelUnavailableError,
)
from app.modules.ai.guardrails import (
    contains_high_risk_instruction,
    contains_obvious_pii,
    contains_url,
)
from app.modules.ai.models import AiPurpose, AiRunStatus
from app.modules.ai.prompts import (
    BENCHMARK_SIMILARITY_PROMPT_VERSION,
    BENCHMARK_SIMILARITY_SCHEMA_VERSION,
)
from app.modules.ai.repository import AiRunRepository
from app.modules.auth.models import UserRecord
from app.modules.benchmarks.errors import (
    BenchmarkConflictError,
    BenchmarkInvalidStateError,
    BenchmarkNotFoundError,
    BenchmarkSimilarityUnavailableError,
)
from app.modules.benchmarks.models import (
    BenchmarkCaseRecord,
    BenchmarkReviewDecision,
    BenchmarkSimilarityCandidate,
    BenchmarkSimilarityInput,
    BenchmarkSimilarityOutput,
    BenchmarkStatus,
    BenchmarkTargetProblem,
    PublicBenchmarkMapPoint,
    SimilarBenchmarkCase,
)
from app.modules.benchmarks.repository import BenchmarkRepository
from app.modules.benchmarks.schemas import BenchmarkSubmissionRequest
from app.modules.problems.repository import ProblemRepository
from app.modules.problems.service import ProblemService
from app.modules.questionnaires.repository import QuestionnaireRepository
from app.modules.resolutions.models import ResolutionReportStatus
from app.modules.resolutions.repository import ResolutionRepository


class BenchmarkService:
    def __init__(
        self,
        *,
        repository: BenchmarkRepository,
        resolution_repository: ResolutionRepository,
        questionnaire_repository: QuestionnaireRepository,
        problem_repository: ProblemRepository,
        problem_service: ProblemService,
        ai_repository: AiRunRepository,
        similarity_model: BenchmarkSimilarityModel,
        similarity_model_name: str,
        candidate_limit: int = 50,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self._repository = repository
        self._resolution_repository = resolution_repository
        self._questionnaire_repository = questionnaire_repository
        self._problem_repository = problem_repository
        self._problem_service = problem_service
        self._ai_repository = ai_repository
        self._similarity_model = similarity_model
        self._similarity_model_name = similarity_model_name
        self._candidate_limit = candidate_limit
        self._clock = clock or (lambda: datetime.now(UTC))

    async def submit(
        self, user: UserRecord, resolution_id: str, request: BenchmarkSubmissionRequest
    ) -> BenchmarkCaseRecord:
        await self._ensure_ready()
        resolution = await self._resolution_repository.get(resolution_id)
        if resolution is None or resolution.manager_id != user.id:
            raise BenchmarkNotFoundError
        questionnaire = await self._questionnaire_repository.get(resolution.questionnaire_id)
        if (
            questionnaire is None
            or not user.jurisdiction_confirmed
            or questionnaire.manager_id != user.id
            or questionnaire.context.jurisdiction_city != user.jurisdiction.city
            or questionnaire.context.jurisdiction_state != user.jurisdiction.state
            or questionnaire.context.sector is not user.sector
        ):
            raise BenchmarkNotFoundError
        if (
            resolution.report_status is not ResolutionReportStatus.READY
            or resolution.report is None
        ):
            raise BenchmarkInvalidStateError
        if await self._repository.get_by_resolution(resolution.id) is not None:
            raise BenchmarkConflictError
        context = questionnaire.context
        now = self._clock()
        return await self._repository.create(
            BenchmarkCaseRecord(
                id=str(uuid4()),
                resolution_id=resolution.id,
                problem_id=resolution.problem_id,
                manager_id=user.id,
                axis_name=context.axis_name,
                component_identifier=context.component_identifier,
                item_identifier=context.item_identifier,
                sector=context.sector,
                jurisdiction_city=context.jurisdiction_city,
                jurisdiction_state=context.jurisdiction_state,
                institutional_contact_label=request.institutional_contact_label.strip(),
                institutional_contact_email=request.institutional_contact_email,
                publication_authorized=request.publication_authorized,
                contact_authorized=request.contact_authorized,
                status=BenchmarkStatus.PENDING_REVIEW,
                created_at=now,
                updated_at=now,
            )
        )

    async def review(
        self,
        admin: UserRecord,
        case_id: str,
        *,
        decision: BenchmarkReviewDecision,
        comment: str | None,
    ) -> BenchmarkCaseRecord:
        await self._repository.ensure_ready()
        return await self._repository.review(
            case_id,
            approved=decision is BenchmarkReviewDecision.APPROVE,
            reviewer_id=admin.id,
            comment=comment,
            reviewed_at=self._clock(),
        )

    async def similar_for_manager(
        self, user: UserRecord, problem_id: str, *, limit: int
    ) -> list[SimilarBenchmarkCase]:
        await self._ensure_ready()
        await self._problem_service.detail(user, problem_id)
        problem = await self._problem_repository.get_problem(problem_id)
        if problem is None:
            raise BenchmarkNotFoundError
        eligible = [
            case
            for case in await self._repository.list_candidates(limit=self._candidate_limit)
            if case.manager_id != user.id
        ]
        candidates: list[BenchmarkSimilarityCandidate] = []
        cases_by_id: dict[str, BenchmarkCaseRecord] = {}
        source_ids = [problem.source.climate_assessment_id]
        for case in eligible:
            resolution = await self._resolution_repository.get(case.resolution_id)
            if (
                resolution is None
                or resolution.report_status is not ResolutionReportStatus.READY
                or resolution.report is None
            ):
                continue
            report = resolution.report
            candidates.append(
                BenchmarkSimilarityCandidate(
                    benchmark_case_id=case.id,
                    axis_name=case.axis_name,
                    component_identifier=case.component_identifier,
                    item_identifier=case.item_identifier,
                    sector=case.sector,
                    report_title=report.title,
                    problem_context=report.problem_context,
                    actions_reported=report.actions_reported,
                    outcomes_reported=report.outcomes_reported,
                )
            )
            source_ids.extend(report.source_ids)
            cases_by_id[case.id] = case
        if not candidates:
            return []
        payload = BenchmarkSimilarityInput(
            target=BenchmarkTargetProblem(
                problem_id=problem.id,
                axis_name=problem.axis_name,
                component_identifier=problem.component_identifier,
                item_identifier=problem.item_identifier,
                source_description=problem.source_description,
                sector=user.sector,
            ),
            candidates=candidates,
        )
        input_hash = self._input_hash(payload)
        run = await self._ai_repository.create_or_get(
            purpose=AiPurpose.BENCHMARK_SIMILARITY,
            resource_id=problem.id,
            model=self._similarity_model_name,
            prompt_version=BENCHMARK_SIMILARITY_PROMPT_VERSION,
            schema_version=BENCHMARK_SIMILARITY_SCHEMA_VERSION,
            source_ids=list(dict.fromkeys(source_ids)),
            input_hash=input_hash,
            created_at=self._clock(),
        )
        output: BenchmarkSimilarityOutput
        if run.status is AiRunStatus.COMPLETED:
            if not isinstance(run.output, BenchmarkSimilarityOutput):
                raise BenchmarkSimilarityUnavailableError
            output = run.output
        elif run.status is AiRunStatus.RUNNING:
            raise BenchmarkSimilarityUnavailableError
        else:
            running = await self._ai_repository.mark_running(run.id, started_at=self._clock())
            try:
                result = await self._similarity_model.classify(
                    payload,
                    ai_run_id=running.id,
                    safety_identifier=sha256(f"benchmark:{user.id}".encode()).hexdigest(),
                )
                self._validate_similarity_output(result.output, candidates)
            except BenchmarkSimilarityModelContractError:
                await self._ai_repository.mark_failed(
                    running.id, error_code="MODEL_CONTRACT_ERROR", completed_at=self._clock()
                )
                raise BenchmarkSimilarityUnavailableError from None
            except BenchmarkSimilarityModelUnavailableError:
                await self._ai_repository.mark_failed(
                    running.id, error_code="MODEL_UNAVAILABLE", completed_at=self._clock()
                )
                raise BenchmarkSimilarityUnavailableError from None
            completed = await self._ai_repository.mark_completed(
                running.id, result=result, completed_at=self._clock()
            )
            output = result.output
            run = completed
        matches = [
            SimilarBenchmarkCase(
                case=cases_by_id[match.benchmark_case_id],
                confidence=match.confidence,
                explanation=match.explanation,
                ai_run_id=run.id,
            )
            for match in output.matches
            if match.similar
        ]
        matches.sort(key=lambda item: (-item.confidence, item.case.id))
        return matches[:limit]

    async def public_points(self, *, limit: int) -> list[PublicBenchmarkMapPoint]:
        await self._repository.ensure_ready()
        points: list[PublicBenchmarkMapPoint] = []
        for case in await self._repository.list_approved(limit=limit):
            problem = await self._problem_repository.get_problem(case.problem_id)
            geometry = problem.jurisdiction.regional_geometry if problem is not None else None
            if geometry is None and problem is not None:
                geometry = await self._problem_repository.get_regional_geometry(
                    entity_id=problem.jurisdiction.entity_id,
                    mapping_version=problem.jurisdiction.mapping_version,
                )
            points.append(
                PublicBenchmarkMapPoint(
                    case=case,
                    position=geometry.centroid if geometry is not None else None,
                )
            )
        return points

    async def _ensure_ready(self) -> None:
        await self._repository.ensure_ready()
        await self._resolution_repository.ensure_ready()
        await self._questionnaire_repository.ensure_ready()
        await self._problem_repository.ensure_ready()
        await self._ai_repository.ensure_ready()

    def _input_hash(self, payload: BenchmarkSimilarityInput) -> str:
        content = {
            "model": self._similarity_model_name,
            "prompt_version": BENCHMARK_SIMILARITY_PROMPT_VERSION,
            "schema_version": BENCHMARK_SIMILARITY_SCHEMA_VERSION,
            "payload": payload.model_dump(mode="json"),
        }
        return sha256(
            json.dumps(content, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest()

    @staticmethod
    def _validate_similarity_output(
        output: BenchmarkSimilarityOutput,
        candidates: list[BenchmarkSimilarityCandidate],
    ) -> None:
        expected = {candidate.benchmark_case_id for candidate in candidates}
        received = [match.benchmark_case_id for match in output.matches]
        if len(received) != len(set(received)) or set(received) != expected:
            raise BenchmarkSimilarityModelContractError("Candidate identifiers do not match")
        for match in output.matches:
            if (
                contains_obvious_pii(match.explanation)
                or contains_url(match.explanation)
                or contains_high_risk_instruction(match.explanation)
            ):
                raise BenchmarkSimilarityModelContractError(
                    "Similarity explanation violates privacy guardrails"
                )
