"""In-memory problem repository for deterministic integration tests."""

from datetime import datetime
from uuid import uuid4

from app.modules.auth.models import Sector
from app.modules.problems.models import (
    ClimateAssessmentSource,
    DiagnosticStatus,
    JurisdictionScope,
    MaterializationReport,
    MaterializationRun,
    MaterializationSpec,
    PrioritizationResult,
    PrioritizationRun,
    PriorityBandRules,
    ProblemDraft,
    ProblemRecord,
    ProblemSelection,
    PublicAssessmentAggregate,
    RegionalGeometry,
)


class InMemoryProblemRepository:
    def __init__(self) -> None:
        self.completed_imports: set[str] = set()
        self.assessments: dict[tuple[str, str], list[ClimateAssessmentSource]] = {}
        self.materializations: list[MaterializationRun] = []
        self.problems: dict[str, ProblemRecord] = {}
        self.prioritizations: list[PrioritizationRun] = []
        self.results: list[PrioritizationResult] = []
        self.selections: dict[tuple[str, str], ProblemSelection] = {}
        self.selection_audits: list[dict[str, object]] = []
        self.regional_geometries: dict[tuple[str, str], RegionalGeometry] = {}
        self.public_assessment_aggregates: list[PublicAssessmentAggregate] = []

    async def ensure_ready(self) -> None:
        return None

    async def completed_import_exists(self, data_import_id: str) -> bool:
        return data_import_id in self.completed_imports

    async def list_assessments(
        self, data_import_id: str, entity_id: str
    ) -> list[ClimateAssessmentSource]:
        return list(self.assessments.get((data_import_id, entity_id), []))

    async def find_materialization(self, spec: MaterializationSpec) -> MaterializationRun | None:
        for run in self.materializations:
            if (
                run.spec.data_import_id == spec.data_import_id
                and run.spec.entity_id == spec.entity_id
                and run.spec.rule_version == spec.rule_version
            ):
                return run.model_copy(update={"already_materialized": True})
        return None

    async def save_materialization(
        self,
        *,
        spec: MaterializationSpec,
        jurisdiction: JurisdictionScope,
        report: MaterializationReport,
        problems: list[ProblemDraft],
        created_at: datetime,
    ) -> MaterializationRun:
        run = MaterializationRun(
            id=str(uuid4()),
            spec=spec,
            jurisdiction=jurisdiction,
            report=report,
            created_at=created_at,
        )
        self.materializations.append(run)
        for draft in problems:
            identifier = str(uuid4())
            self.problems[identifier] = ProblemRecord(
                id=identifier,
                materialization_run_id=run.id,
                data_import_id=spec.data_import_id,
                **draft.model_dump(mode="python"),
                created_at=created_at,
            )
        return run

    async def get_materialization(self, run_id: str) -> MaterializationRun | None:
        return next((run for run in self.materializations if run.id == run_id), None)

    async def list_problems_for_materialization(self, run_id: str) -> list[ProblemRecord]:
        return sorted(
            (
                problem
                for problem in self.problems.values()
                if problem.materialization_run_id == run_id
            ),
            key=lambda problem: problem.source.source_record_number,
        )

    async def get_regional_geometry(
        self, *, entity_id: str, mapping_version: str
    ) -> RegionalGeometry | None:
        return self.regional_geometries.get((entity_id, mapping_version))

    async def get_latest_regional_geometry(self, *, entity_id: str) -> RegionalGeometry | None:
        matches = [
            geometry
            for (stored_entity_id, _mapping_version), geometry in self.regional_geometries.items()
            if stored_entity_id == entity_id
        ]
        return matches[-1] if matches else None

    async def list_public_assessment_aggregates(
        self, *, limit: int
    ) -> list[PublicAssessmentAggregate]:
        return self.public_assessment_aggregates[:limit]

    async def save_regional_geometry(
        self,
        *,
        entity_id: str,
        mapping_version: str,
        geometry: RegionalGeometry,
        created_at: datetime,
    ) -> RegionalGeometry:
        del created_at
        key = (entity_id, mapping_version)
        existing = self.regional_geometries.get(key)
        if existing is not None and existing != geometry:
            raise ValueError("Regional geometry mapping version already exists with different data")
        self.regional_geometries[key] = geometry
        return geometry

    async def find_prioritization(
        self, materialization_run_id: str, sector: Sector, run_version: str
    ) -> PrioritizationRun | None:
        return next(
            (
                run
                for run in self.prioritizations
                if run.materialization_run_id == materialization_run_id
                and run.sector is sector
                and run.run_version == run_version
            ),
            None,
        )

    async def save_prioritization(
        self,
        *,
        materialization: MaterializationRun,
        sector: Sector,
        status: DiagnosticStatus,
        rubric_version: str | None,
        weights_version: str,
        band_rules: PriorityBandRules | None,
        run_version: str,
        input_hash: str,
        results: list[PrioritizationResult],
        created_at: datetime,
    ) -> PrioritizationRun:
        identifier = str(uuid4())
        persisted_results = [
            result.model_copy(
                update={
                    "id": str(uuid4()),
                    "prioritization_run_id": identifier,
                }
            )
            for result in results
        ]
        ordered = sorted(
            (result for result in persisted_results if result.rank is not None),
            key=lambda result: result.rank or 0,
        )
        top_ids = [result.problem_id for result in ordered[:3]]
        run = PrioritizationRun(
            id=identifier,
            materialization_run_id=materialization.id,
            jurisdiction=materialization.jurisdiction,
            sector=sector,
            status=status,
            rubric_version=rubric_version,
            weights_version=weights_version,
            band_rules=band_rules,
            run_version=run_version,
            input_hash=input_hash,
            candidate_count=len(persisted_results),
            ranked_count=len(ordered),
            top_problem_ids=top_ids,
            recommended_problem_id=top_ids[0] if top_ids else None,
            created_at=created_at,
        )
        self.prioritizations.append(run)
        self.results.extend(persisted_results)
        return run

    async def find_current_prioritization(
        self, *, city: str, state: str, sector: Sector
    ) -> PrioritizationRun | None:
        matches = [
            run
            for run in self.prioritizations
            if run.jurisdiction.city == city
            and run.jurisdiction.state == state
            and run.sector is sector
        ]
        return matches[-1] if matches else None

    async def list_ready_prioritizations(self, *, limit: int) -> list[PrioritizationRun]:
        return [
            run
            for run in reversed(self.prioritizations)
            if run.status is DiagnosticStatus.READY and run.ranked_count > 0
        ][:limit]

    async def list_ranked_results(
        self, run_id: str, *, after_rank: int, limit: int
    ) -> list[PrioritizationResult]:
        matches = sorted(
            (
                result
                for result in self.results
                if result.prioritization_run_id == run_id
                and result.rank is not None
                and result.rank > after_rank
            ),
            key=lambda result: result.rank or 0,
        )
        return matches[:limit]

    async def get_result(self, run_id: str, problem_id: str) -> PrioritizationResult | None:
        return next(
            (
                result
                for result in self.results
                if result.prioritization_run_id == run_id and result.problem_id == problem_id
            ),
            None,
        )

    async def get_problem(self, problem_id: str) -> ProblemRecord | None:
        return self.problems.get(problem_id)

    async def list_problems_by_ids(self, problem_ids: list[str]) -> list[ProblemRecord]:
        return [self.problems[value] for value in problem_ids if value in self.problems]

    async def save_selection(
        self,
        *,
        run: PrioritizationRun,
        manager_id: str,
        problem_id: str,
        selection_reason: str | None,
        selected_at: datetime,
    ) -> ProblemSelection:
        key = (run.id, manager_id)
        existing = self.selections.get(key)
        selection = ProblemSelection(
            id=existing.id if existing else str(uuid4()),
            prioritization_run_id=run.id,
            problem_id=problem_id,
            manager_id=manager_id,
            selected_from_top_three=problem_id in run.top_problem_ids,
            selection_reason=selection_reason,
            selected_at=selected_at,
        )
        self.selections[key] = selection
        return selection

    async def get_selection(self, *, run_id: str, manager_id: str) -> ProblemSelection | None:
        return self.selections.get((run_id, manager_id))

    async def add_selection_audit(
        self,
        *,
        run_id: str,
        problem_id: str,
        manager_id: str,
        selected_from_top_three: bool,
        request_id: str,
        created_at: datetime,
    ) -> None:
        self.selection_audits.append(
            {
                "run_id": run_id,
                "problem_id": problem_id,
                "manager_id": manager_id,
                "selected_from_top_three": selected_from_top_three,
                "request_id": request_id,
                "created_at": created_at,
            }
        )
