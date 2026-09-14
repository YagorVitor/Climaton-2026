"""Materialization, deterministic ranking, retrieval, and human selection."""

import asyncio
import base64
import binascii
import hashlib
import json
from collections import Counter
from collections.abc import Callable
from datetime import UTC, datetime
from decimal import Decimal

from app.modules.auth.models import Sector, UserRecord
from app.modules.climate_data.schemas import ScoreClassification
from app.modules.prioritization.calculator import WEIGHTS_VERSION, calculate_prioritization
from app.modules.problems.errors import (
    DataImportNotFoundError,
    EntityNotFoundError,
    InvalidCursorError,
    InvalidDiagnosticStateError,
    JurisdictionNotConfirmedError,
    PrioritizationInputError,
    ProblemNotFoundError,
    ProblemSelectionRequiredError,
)
from app.modules.problems.models import (
    DiagnosticStatus,
    GeospatialContextStatus,
    JurisdictionScope,
    MaterializationReport,
    MaterializationRun,
    MaterializationSpec,
    PrioritizationResult,
    PrioritizationRun,
    PrioritizationSpec,
    PriorityBand,
    ProblemDraft,
    ProblemRecord,
    ProblemSelection,
    RegionalGeometry,
    SelectedProblemContext,
    SourceReference,
)
from app.modules.problems.repository import ProblemRepository
from app.modules.problems.schemas import (
    DiagnosticResponse,
    ManagerGeospatialContextResponse,
    PublicAssessmentRegion,
    PublicProblemListResponse,
    PublicProblemMapItem,
    PublicProblemRegion,
    RankedProblemResponse,
    RegionalMetricsResponse,
    RegionalPriorityCluster,
    RegionalScopeResponse,
    SelectionRequest,
    ranked_problem_response,
)

IBGE_STATE_CODES = {
    "11": "RO",
    "12": "AC",
    "13": "AM",
    "14": "RR",
    "15": "PA",
    "16": "AP",
    "17": "TO",
    "21": "MA",
    "22": "PI",
    "23": "CE",
    "24": "RN",
    "25": "PB",
    "26": "PE",
    "27": "AL",
    "28": "SE",
    "29": "BA",
    "31": "MG",
    "32": "ES",
    "33": "RJ",
    "35": "SP",
    "41": "PR",
    "42": "SC",
    "43": "RS",
    "50": "MS",
    "51": "MT",
    "52": "GO",
    "53": "DF",
}

_NON_CANDIDATE_CLASSIFICATIONS = {
    ScoreClassification.NAO_AVALIADO,
    ScoreClassification.NAO_SE_APLICA,
}


class ProblemService:
    def __init__(
        self,
        *,
        repository: ProblemRepository,
        clock: Callable[[], datetime] | None = None,
        automatic_initial_diagnostic: bool = False,
    ) -> None:
        self._repository = repository
        self._clock = clock or (lambda: datetime.now(UTC))
        self._automatic_initial_diagnostic = automatic_initial_diagnostic
        self._initial_diagnostic_lock = asyncio.Lock()

    async def materialize(self, spec: MaterializationSpec) -> MaterializationRun:
        await self._repository.ensure_ready()
        if any(
            classification in _NON_CANDIDATE_CLASSIFICATIONS
            for classification in spec.included_classifications
        ):
            raise PrioritizationInputError(
                "Non-evaluated and non-applicable records cannot become candidates."
            )
        existing = await self._repository.find_materialization(spec)
        if existing is not None:
            if existing.spec != spec:
                raise PrioritizationInputError(
                    "Materialization version already exists with different inputs."
                )
            return existing
        if not await self._repository.completed_import_exists(spec.data_import_id):
            raise DataImportNotFoundError
        assessments = await self._repository.list_assessments(spec.data_import_id, spec.entity_id)
        if not assessments:
            raise EntityNotFoundError

        first = assessments[0]
        jurisdiction = JurisdictionScope(
            entity_id=spec.entity_id,
            entity_name=first.entity_name,
            entity_type=first.entity_type,
            city=" ".join(spec.jurisdiction_city.split()),
            state=spec.jurisdiction_state.upper(),
            mapping_version=spec.mapping_version,
            regional_geometry=spec.regional_geometry,
        )
        ignored: Counter[str] = Counter()
        drafts: list[ProblemDraft] = []
        included = set(spec.included_classifications)
        for assessment in assessments:
            if (
                assessment.entity_name != first.entity_name
                or assessment.entity_type != first.entity_type
            ):
                ignored["INCONSISTENT_ENTITY"] += 1
                continue
            if assessment.is_consolidated:
                ignored["CONSOLIDATED"] += 1
                continue
            if assessment.confidentiality_status != "P":
                ignored["CONFIDENTIAL"] += 1
                continue
            if assessment.score_classification not in included:
                ignored["CLASSIFICATION_NOT_SELECTED"] += 1
                continue
            if (
                assessment.score_classification is None
                or assessment.assessment_comment is None
                or not assessment.assessment_comment.strip()
            ):
                ignored["INCOMPLETE_SOURCE"] += 1
                continue
            drafts.append(
                ProblemDraft(
                    jurisdiction=jurisdiction,
                    axis_name=assessment.axis_name,
                    component_identifier=assessment.component_identifier,
                    item_identifier=assessment.item_identifier,
                    source_description=assessment.assessment_comment,
                    maturity_status=assessment.score_classification,
                    source_score_value=assessment.score_value,
                    source=SourceReference(
                        data_import_id=assessment.data_import_id,
                        climate_assessment_id=assessment.id,
                        assessment_item_id=assessment.assessment_item_id,
                        source_record_number=assessment.source_record_number,
                        assessment_version=assessment.assessment_version,
                    ),
                )
            )

        report = MaterializationReport(
            examined_records=len(assessments),
            candidates_created=len(drafts),
            ignored_records=sum(ignored.values()),
            ignored_by_reason=dict(sorted(ignored.items())),
        )
        return await self._repository.save_materialization(
            spec=spec,
            jurisdiction=jurisdiction,
            report=report,
            problems=drafts,
            created_at=self._clock(),
        )

    async def prioritize(self, spec: PrioritizationSpec) -> PrioritizationRun:
        await self._repository.ensure_ready()
        input_hash = self._prioritization_input_hash(spec)
        existing = await self._repository.find_prioritization(
            spec.materialization_run_id, spec.sector, spec.run_version
        )
        if existing is not None:
            if existing.input_hash != input_hash:
                raise PrioritizationInputError(
                    "Prioritization version already exists with different inputs."
                )
            return existing
        materialization = await self._repository.get_materialization(spec.materialization_run_id)
        if materialization is None:
            raise EntityNotFoundError
        problems = await self._repository.list_problems_for_materialization(materialization.id)
        problem_ids = [problem.id for problem in problems]
        input_problem_ids = [item.problem_id for item in spec.criteria_by_problem]
        if len(input_problem_ids) != len(set(input_problem_ids)) or not set(
            input_problem_ids
        ).issubset(problem_ids):
            raise PrioritizationInputError(
                "Criteria must reference each materialized candidate at most once."
            )
        calculation_run_id = "pending-persistence"
        status, results = calculate_prioritization(
            run_id=calculation_run_id,
            problem_ids=problem_ids,
            criteria_by_problem=spec.criteria_by_problem,
            rubric_version=spec.rubric_version,
            band_rules=spec.band_rules,
        )
        return await self._repository.save_prioritization(
            materialization=materialization,
            sector=spec.sector,
            status=status,
            rubric_version=spec.rubric_version,
            weights_version=WEIGHTS_VERSION,
            band_rules=spec.band_rules,
            run_version=spec.run_version,
            input_hash=input_hash,
            results=results,
            created_at=self._clock(),
        )

    async def register_regional_geometry(
        self,
        *,
        entity_id: str,
        mapping_version: str,
        geometry: RegionalGeometry,
    ) -> RegionalGeometry:
        """Persist an independently versioned geometry for an existing territorial mapping."""

        await self._repository.ensure_ready()
        return await self._repository.save_regional_geometry(
            entity_id=entity_id,
            mapping_version=mapping_version,
            geometry=geometry,
            created_at=self._clock(),
        )

    async def top(self, user: UserRecord) -> DiagnosticResponse:
        run = await self._authorized_current_run(user)
        if self._automatic_initial_diagnostic:
            from app.modules.problems.initial_diagnostic import ensure_initial_diagnostic

            async with self._initial_diagnostic_lock:
                await ensure_initial_diagnostic(self, self._repository, user, run)
            run = await self._authorized_current_run(user)
        if run is None:
            return self._pending_configuration(user.sector)
        if run.status is not DiagnosticStatus.READY:
            return self._empty_response(run)
        items = await self._ranked_items(run, after_rank=0, limit=3)
        return self._response(run, items=items)

    async def list_ranked(
        self, user: UserRecord, *, cursor: str | None, limit: int
    ) -> DiagnosticResponse:
        run = await self._authorized_current_run(user)
        if run is None:
            return self._pending_configuration(user.sector)
        if run.status is not DiagnosticStatus.READY:
            return self._empty_response(run)
        after_rank = self._decode_cursor(cursor, expected_run_id=run.id) if cursor else 0
        items = await self._ranked_items(run, after_rank=after_rank, limit=limit + 1)
        has_more = len(items) > limit
        visible = items[:limit]
        next_cursor = (
            self._encode_cursor(run.id, visible[-1].rank) if has_more and visible else None
        )
        return self._response(run, items=visible, next_cursor=next_cursor)

    async def detail(self, user: UserRecord, problem_id: str) -> RankedProblemResponse:
        run = await self._authorized_current_run(user)
        if run is None or run.status is not DiagnosticStatus.READY:
            raise InvalidDiagnosticStateError
        result = await self._repository.get_result(run.id, problem_id)
        problem = await self._repository.get_problem(problem_id)
        if result is None or problem is None or result.rank is None:
            raise ProblemNotFoundError
        return self._item(run, problem, result)

    async def geospatial_context(self, user: UserRecord) -> ManagerGeospatialContextResponse:
        """Return one authorized regional source of truth for map and metric consumers."""

        run = await self._authorized_current_run(user)
        if run is None:
            return ManagerGeospatialContextResponse(
                status=GeospatialContextStatus.PENDING_CONFIGURATION,
                diagnostic_status=DiagnosticStatus.PENDING_CONFIGURATION,
                prioritization_run_id=None,
                run_version=None,
                scope=RegionalScopeResponse(
                    region_id=None,
                    region_name=user.jurisdiction.city,
                    region_type="UNRESOLVED",
                    state_code=user.jurisdiction.state,
                    city=user.jurisdiction.city,
                    mapping_version=None,
                ),
                geometry=None,
                metrics=RegionalMetricsResponse(
                    candidate_count=0,
                    ranked_count=0,
                    top_three_count=0,
                    high_priority_count=0,
                    medium_priority_count=0,
                    lower_priority_count=0,
                    complete_coverage_count=0,
                    confidence_available_count=0,
                ),
                priority_clusters=[],
            )

        results = await self._repository.list_ranked_results(
            run.id,
            after_rank=0,
            limit=max(run.candidate_count, 1),
        )
        high_count = sum(result.priority_band is PriorityBand.RED for result in results)
        medium_count = sum(result.priority_band is PriorityBand.YELLOW for result in results)
        lower_count = sum(result.priority_band is PriorityBand.GREEN for result in results)
        metrics = RegionalMetricsResponse(
            candidate_count=run.candidate_count,
            ranked_count=run.ranked_count,
            top_three_count=min(run.ranked_count, 3),
            high_priority_count=high_count,
            medium_priority_count=medium_count,
            lower_priority_count=lower_count,
            complete_coverage_count=sum(result.coverage == Decimal("1") for result in results),
            confidence_available_count=sum(result.confidence is not None for result in results),
        )
        geometry = run.jurisdiction.regional_geometry
        if geometry is None:
            geometry = await self._repository.get_regional_geometry(
                entity_id=run.jurisdiction.entity_id,
                mapping_version=run.jurisdiction.mapping_version,
            )
        clusters = (
            [
                RegionalPriorityCluster(
                    id=f"regional-priorities:{run.id}",
                    position=geometry.centroid,
                    ranked_problem_count=run.ranked_count,
                    high_priority_count=high_count,
                    medium_priority_count=medium_count,
                    lower_priority_count=lower_count,
                    top_problem_ids=run.top_problem_ids,
                )
            ]
            if geometry is not None and run.ranked_count > 0
            else []
        )
        if run.status is not DiagnosticStatus.READY:
            context_status = GeospatialContextStatus.PENDING_DIAGNOSTIC
        elif geometry is None:
            context_status = GeospatialContextStatus.PENDING_GEOMETRY
        else:
            context_status = GeospatialContextStatus.READY
        return ManagerGeospatialContextResponse(
            status=context_status,
            diagnostic_status=run.status,
            prioritization_run_id=run.id,
            run_version=run.run_version,
            scope=RegionalScopeResponse(
                region_id=run.jurisdiction.entity_id,
                region_name=run.jurisdiction.entity_name,
                region_type=run.jurisdiction.entity_type,
                state_code=run.jurisdiction.state,
                city=run.jurisdiction.city,
                mapping_version=run.jurisdiction.mapping_version,
            ),
            geometry=geometry,
            metrics=metrics,
            priority_clusters=clusters,
        )

    async def public_problems(self, *, region_limit: int) -> PublicProblemListResponse:
        """Return public top-three aggregates for all ready, georeferenced regions."""

        await self._repository.ensure_ready()
        regions: list[PublicProblemRegion] = []
        seen_scopes: set[tuple[str, str, Sector]] = set()
        runs = await self._repository.list_ready_prioritizations(limit=region_limit * 3)
        for run in runs:
            if run.weights_version == "governance-gap-v1":
                continue
            scope_key = (run.jurisdiction.entity_id, run.jurisdiction.mapping_version, run.sector)
            if scope_key in seen_scopes:
                continue
            geometry = run.jurisdiction.regional_geometry
            if geometry is None:
                geometry = await self._repository.get_regional_geometry(
                    entity_id=run.jurisdiction.entity_id,
                    mapping_version=run.jurisdiction.mapping_version,
                )
            if geometry is None:
                continue
            results = await self._repository.list_ranked_results(
                run.id, after_rank=0, limit=max(run.ranked_count, 1)
            )
            problem_lookup = {
                problem.id: problem
                for problem in await self._repository.list_problems_by_ids(
                    [result.problem_id for result in results]
                )
            }
            items: list[PublicProblemMapItem] = []
            for result in results[:3]:
                problem = problem_lookup.get(result.problem_id)
                if (
                    problem is None
                    or result.rank is None
                    or result.priority_score is None
                    or result.priority_band is None
                ):
                    continue
                items.append(
                    PublicProblemMapItem(
                        id=problem.id,
                        rank=result.rank,
                        axis_name=problem.axis_name,
                        component_identifier=problem.component_identifier,
                        item_identifier=problem.item_identifier,
                        description=problem.source_description,
                        maturity_status=problem.maturity_status.value,
                        priority_score=result.priority_score,
                        priority_band=result.priority_band,
                        coverage=result.coverage,
                        confidence=result.confidence,
                        is_top_three=True,
                    )
                )
            if not items:
                continue
            regions.append(
                PublicProblemRegion(
                    id=run.id,
                    entity_id=run.jurisdiction.entity_id,
                    region_name=run.jurisdiction.entity_name,
                    region_type=run.jurisdiction.entity_type,
                    state_code=run.jurisdiction.state,
                    city=run.jurisdiction.city,
                    sector=run.sector,
                    run_version=run.run_version,
                    geometry=geometry,
                    ranked_problem_count=run.ranked_count,
                    high_priority_count=sum(
                        result.priority_band is PriorityBand.RED for result in results
                    ),
                    medium_priority_count=sum(
                        result.priority_band is PriorityBand.YELLOW for result in results
                    ),
                    lower_priority_count=sum(
                        result.priority_band is PriorityBand.GREEN for result in results
                    ),
                    items=items,
                )
            )
            seen_scopes.add(scope_key)
            if len(regions) >= region_limit:
                break
        assessment_regions: list[PublicAssessmentRegion] = []
        aggregates = await self._repository.list_public_assessment_aggregates(limit=region_limit)
        for aggregate in aggregates:
            geometry = await self._repository.get_latest_regional_geometry(
                entity_id=aggregate.entity_id
            )
            state_code = IBGE_STATE_CODES.get(aggregate.entity_id[:2])
            if geometry is None or state_code is None:
                continue
            assessment_regions.append(
                PublicAssessmentRegion.from_aggregate(
                    aggregate,
                    state_code=state_code,
                    geometry=geometry,
                )
            )
        return PublicProblemListResponse(
            regions=regions,
            assessment_regions=assessment_regions,
        )

    async def select(
        self,
        user: UserRecord,
        run_id: str,
        request: SelectionRequest,
        *,
        request_id: str,
    ) -> ProblemSelection:
        run = await self._authorized_current_run(user)
        if run is None or run.id != run_id:
            raise ProblemNotFoundError
        if run.status is not DiagnosticStatus.READY:
            raise InvalidDiagnosticStateError
        result = await self._repository.get_result(run.id, request.problem_id)
        if result is None or result.rank is None:
            raise ProblemNotFoundError
        now = self._clock()
        selection = await self._repository.save_selection(
            run=run,
            manager_id=user.id,
            problem_id=request.problem_id,
            selection_reason=request.selection_reason,
            selected_at=now,
        )
        await self._repository.add_selection_audit(
            run_id=run.id,
            problem_id=request.problem_id,
            manager_id=user.id,
            selected_from_top_three=selection.selected_from_top_three,
            request_id=request_id,
            created_at=now,
        )
        return selection

    async def selected_context(self, user: UserRecord, problem_id: str) -> SelectedProblemContext:
        """Return only the current problem explicitly selected by this manager."""

        run = await self._authorized_current_run(user)
        if run is None or run.status is not DiagnosticStatus.READY:
            raise InvalidDiagnosticStateError
        selection = await self._repository.get_selection(run_id=run.id, manager_id=user.id)
        if selection is None or selection.problem_id != problem_id:
            raise ProblemSelectionRequiredError
        result = await self._repository.get_result(run.id, problem_id)
        problem = await self._repository.get_problem(problem_id)
        if result is None or problem is None or result.rank is None:
            raise ProblemNotFoundError
        return SelectedProblemContext(
            run=run,
            problem=problem,
            result=result,
            selection=selection,
        )

    async def _authorized_current_run(self, user: UserRecord) -> PrioritizationRun | None:
        await self._repository.ensure_ready()
        if not user.jurisdiction_confirmed:
            raise JurisdictionNotConfirmedError
        return await self._repository.find_current_prioritization(
            city=user.jurisdiction.city,
            state=user.jurisdiction.state,
            sector=user.sector,
        )

    async def _ranked_items(
        self, run: PrioritizationRun, *, after_rank: int, limit: int
    ) -> list[RankedProblemResponse]:
        results = await self._repository.list_ranked_results(
            run.id, after_rank=after_rank, limit=limit
        )
        problems = await self._repository.list_problems_by_ids(
            [result.problem_id for result in results]
        )
        problem_lookup = {problem.id: problem for problem in problems}
        return [
            self._item(run, problem_lookup[result.problem_id], result)
            for result in results
            if result.problem_id in problem_lookup and result.rank is not None
        ]

    @staticmethod
    def _item(
        run: PrioritizationRun,
        problem: ProblemRecord,
        result: PrioritizationResult,
    ) -> RankedProblemResponse:
        if result.rank is None or result.priority_score is None or result.priority_band is None:
            raise InvalidDiagnosticStateError
        return ranked_problem_response(
            problem=problem,
            rank=result.rank,
            priority_score=result.priority_score,
            priority_band=result.priority_band,
            coverage=result.coverage,
            confidence=result.confidence,
            criteria=result.criteria,
            top_problem_ids=run.top_problem_ids,
            recommended_problem_id=run.recommended_problem_id,
        )

    @staticmethod
    def _response(
        run: PrioritizationRun,
        *,
        items: list[RankedProblemResponse],
        next_cursor: str | None = None,
    ) -> DiagnosticResponse:
        return DiagnosticResponse(
            status=run.status,
            prioritization_run_id=run.id,
            run_version=run.run_version,
            input_hash=run.input_hash,
            rubric_version=run.rubric_version,
            weights_version=run.weights_version,
            band_rules=run.band_rules,
            sector=run.sector,
            recommended_problem_id=run.recommended_problem_id,
            items=items,
            next_cursor=next_cursor,
        )

    @classmethod
    def _empty_response(cls, run: PrioritizationRun) -> DiagnosticResponse:
        return cls._response(run, items=[])

    @staticmethod
    def _pending_configuration(sector: Sector) -> DiagnosticResponse:
        return DiagnosticResponse(
            status=DiagnosticStatus.PENDING_CONFIGURATION,
            prioritization_run_id=None,
            run_version=None,
            input_hash=None,
            rubric_version=None,
            weights_version=None,
            band_rules=None,
            sector=sector,
            recommended_problem_id=None,
            items=[],
        )

    @staticmethod
    def _encode_cursor(run_id: str, rank: int) -> str:
        return base64.urlsafe_b64encode(f"{run_id}:{rank}".encode()).decode().rstrip("=")

    @staticmethod
    def _decode_cursor(cursor: str, *, expected_run_id: str) -> int:
        try:
            padded = cursor + "=" * (-len(cursor) % 4)
            decoded = base64.urlsafe_b64decode(padded).decode()
            run_id, rank_text = decoded.rsplit(":", 1)
            rank = int(rank_text)
        except (ValueError, UnicodeDecodeError, binascii.Error) as exc:
            raise InvalidCursorError from exc
        if run_id != expected_run_id or rank < 0:
            raise InvalidCursorError
        return rank

    @staticmethod
    def _prioritization_input_hash(spec: PrioritizationSpec) -> str:
        payload = spec.model_dump(mode="json")
        payload["criteria_by_problem"] = sorted(
            payload["criteria_by_problem"], key=lambda item: item["problem_id"]
        )
        for item in payload["criteria_by_problem"]:
            item["criteria"] = sorted(
                item["criteria"], key=lambda criterion: criterion["criterion"]
            )
        canonical = json.dumps(
            payload,
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        )
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()
