from decimal import Decimal
from uuid import uuid4

import pytest

from app.integrations.openai.responses import DiagnosticModelResult, ModelUsage
from app.modules.ai.errors import AiOutputGuardrailError
from app.modules.ai.schemas import (
    CriterionRubric,
    DiagnosticModelInput,
    DiagnosticModelOutput,
    DiagnosticRubric,
    ModelCriterionSuggestion,
)
from app.modules.ai.service import DiagnosticAiService
from app.modules.auth.models import Sector
from app.modules.climate_data.schemas import ScoreClassification
from app.modules.problems.models import (
    ClimateAssessmentSource,
    CriterionName,
    DiagnosticStatus,
    MaterializationSpec,
    PriorityBandRules,
)
from app.modules.problems.service import ProblemService
from tests.ai_fakes import InMemoryAiRunRepository
from tests.problem_fakes import InMemoryProblemRepository


class FakeDiagnosticModel:
    def __init__(self, *, unknown_source: bool = False, missing_scores: bool = False) -> None:
        self.calls = 0
        self.unknown_source = unknown_source
        self.missing_scores = missing_scores

    async def analyze(
        self, payload: DiagnosticModelInput, *, ai_run_id: str
    ) -> DiagnosticModelResult:
        self.calls += 1
        source_id = "unauthorized-source" if self.unknown_source else payload.evidence[0].source_id
        return DiagnosticModelResult(
            response_id=f"response-{ai_run_id}",
            output=DiagnosticModelOutput(
                problem_id=payload.problem.problem_id,
                criteria=[
                    ModelCriterionSuggestion(
                        criterion=criterion,
                        score=None if self.missing_scores else 4,
                        explanation="Synthetic evidence-bound suggestion.",
                        source_ids=[] if self.missing_scores else [source_id],
                        confidence=0.75,
                    )
                    for criterion in CriterionName
                ],
            ),
            usage=ModelUsage(input_tokens=80, output_tokens=40, total_tokens=120),
            latency_ms=25,
        )


def _rubric() -> DiagnosticRubric:
    return DiagnosticRubric(
        version="synthetic-approved-rubric-v1",
        criteria=[
            CriterionRubric(criterion=criterion, guidance="Synthetic approved guidance.")
            for criterion in CriterionName
        ],
    )


async def _seed_problem(repository: InMemoryProblemRepository, service: ProblemService):
    import_id = str(uuid4())
    entity_id = "synthetic-entity"
    repository.completed_imports.add(import_id)
    repository.assessments[(import_id, entity_id)] = [
        ClimateAssessmentSource(
            id=str(uuid4()),
            data_import_id=import_id,
            assessment_item_id="assessment-item-synthetic",
            source_record_number=1,
            assessment_version="Synthetic 2026",
            entity_id=entity_id,
            entity_name="Brasília",
            entity_type="Distrito Federal",
            axis_name="Governance",
            component_identifier="G1",
            item_identifier="A",
            score_classification=ScoreClassification.SEM_PROGRESSO,
            score_value=Decimal("0"),
            assessment_comment="Synthetic public governance evidence.",
            confidentiality_status="P",
            is_consolidated=False,
        )
    ]
    materialization = await service.materialize(
        MaterializationSpec(
            data_import_id=import_id,
            entity_id=entity_id,
            jurisdiction_city="Brasília",
            jurisdiction_state="DF",
            mapping_version="synthetic-map-v1",
            included_classifications=[ScoreClassification.SEM_PROGRESSO],
            rule_version="synthetic-candidates-v1",
        )
    )
    problems = await repository.list_problems_for_materialization(materialization.id)
    return materialization, problems[0]


async def test_ai_suggestions_feed_backend_formula_once_and_are_traceable() -> None:
    problem_repository = InMemoryProblemRepository()
    problem_service = ProblemService(repository=problem_repository)
    materialization, problem = await _seed_problem(problem_repository, problem_service)
    ai_repository = InMemoryAiRunRepository()
    model = FakeDiagnosticModel()
    service = DiagnosticAiService(
        ai_repository=ai_repository,
        problem_repository=problem_repository,
        problem_service=problem_service,
        model=model,
        model_name="gpt-5.6-terra",
        max_run_attempts=2,
    )
    evidence = service.climate_assessment_evidence(problem)

    first = await service.analyze_materialization_and_prioritize(
        materialization_run_id=materialization.id,
        sector=Sector.ENVIRONMENT,
        rubric=_rubric(),
        evidence_by_problem={problem.id: [evidence]},
        band_rules=PriorityBandRules(
            red_min=Decimal("70"),
            yellow_min=Decimal("40"),
            version="synthetic-bands-v1",
        ),
        run_version="synthetic-ai-ranking-v1",
    )
    second = await service.analyze_materialization_and_prioritize(
        materialization_run_id=materialization.id,
        sector=Sector.ENVIRONMENT,
        rubric=_rubric(),
        evidence_by_problem={problem.id: [evidence]},
        band_rules=PriorityBandRules(
            red_min=Decimal("70"),
            yellow_min=Decimal("40"),
            version="synthetic-bands-v1",
        ),
        run_version="synthetic-ai-ranking-v1",
    )

    result = problem_repository.results[0]
    assert first.status is DiagnosticStatus.READY
    assert first.id == second.id
    assert result.priority_score == Decimal("80.00")
    assert all(item.author.value == "model" for item in result.criteria if item.author)
    assert all(item.ai_run_id for item in result.criteria)
    assert model.calls == 1
    assert len(ai_repository.runs) == 1
    ai_run = next(iter(ai_repository.runs.values()))
    assert ai_run.input_tokens == 80
    assert ai_run.output is not None


async def test_ai_output_cannot_cite_source_outside_authorized_context() -> None:
    problem_repository = InMemoryProblemRepository()
    problem_service = ProblemService(repository=problem_repository)
    _materialization, problem = await _seed_problem(problem_repository, problem_service)
    ai_repository = InMemoryAiRunRepository()
    service = DiagnosticAiService(
        ai_repository=ai_repository,
        problem_repository=problem_repository,
        problem_service=problem_service,
        model=FakeDiagnosticModel(unknown_source=True),
        model_name="gpt-5.6-terra",
        max_run_attempts=2,
    )

    with pytest.raises(AiOutputGuardrailError):
        await service.analyze_problem(
            problem=problem,
            sector=Sector.ENVIRONMENT,
            rubric=_rubric(),
            evidence=[service.climate_assessment_evidence(problem)],
        )

    failed = next(iter(ai_repository.runs.values()))
    assert failed.error_code == "OUTPUT_GUARDRAIL_REJECTED"


async def test_ai_missing_scores_remain_pending_without_fictitious_ranking() -> None:
    problem_repository = InMemoryProblemRepository()
    problem_service = ProblemService(repository=problem_repository)
    materialization, problem = await _seed_problem(problem_repository, problem_service)
    service = DiagnosticAiService(
        ai_repository=InMemoryAiRunRepository(),
        problem_repository=problem_repository,
        problem_service=problem_service,
        model=FakeDiagnosticModel(missing_scores=True),
        model_name="gpt-5.6-terra",
        max_run_attempts=2,
    )

    run = await service.analyze_materialization_and_prioritize(
        materialization_run_id=materialization.id,
        sector=Sector.ENVIRONMENT,
        rubric=_rubric(),
        evidence_by_problem={problem.id: [service.climate_assessment_evidence(problem)]},
        band_rules=PriorityBandRules(
            red_min=Decimal("70"),
            yellow_min=Decimal("40"),
            version="synthetic-bands-v1",
        ),
        run_version="synthetic-incomplete-ai-ranking-v1",
    )

    assert run.status is DiagnosticStatus.PENDING_EVIDENCE
    assert run.ranked_count == 0
    assert run.top_problem_ids == []
    assert problem_repository.results[0].priority_score is None
