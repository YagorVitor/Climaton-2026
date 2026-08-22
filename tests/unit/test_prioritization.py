from decimal import Decimal

from app.modules.prioritization.calculator import calculate_prioritization
from app.modules.problems.models import (
    CriterionAssessment,
    CriterionAuthor,
    CriterionName,
    DiagnosticStatus,
    PriorityBand,
    PriorityBandRules,
    ProblemCriteriaInput,
)


def _criteria(problem_id: str, score: int) -> ProblemCriteriaInput:
    return ProblemCriteriaInput(
        problem_id=problem_id,
        criteria=[
            CriterionAssessment(
                criterion=criterion,
                score=score,
                explanation="Synthetic evidence-backed assessment.",
                source_ids=[f"source-{problem_id}"],
                author=CriterionAuthor.HUMAN,
                confidence=Decimal("0.80"),
            )
            for criterion in CriterionName
        ],
    )


def test_formula_ordering_tie_break_and_bands_are_deterministic() -> None:
    status, results = calculate_prioritization(
        run_id="run",
        problem_ids=["problem-c", "problem-b", "problem-a"],
        criteria_by_problem=[
            _criteria("problem-c", 1),
            _criteria("problem-b", 4),
            _criteria("problem-a", 4),
        ],
        rubric_version="synthetic-rubric-v1",
        band_rules=PriorityBandRules(
            red_min=Decimal("70"), yellow_min=Decimal("40"), version="bands-v1"
        ),
    )

    assert status is DiagnosticStatus.READY
    assert [result.problem_id for result in results] == [
        "problem-a",
        "problem-b",
        "problem-c",
    ]
    assert [result.priority_score for result in results] == [
        Decimal("80.00"),
        Decimal("80.00"),
        Decimal("20.00"),
    ]
    assert [result.priority_band for result in results] == [
        PriorityBand.RED,
        PriorityBand.RED,
        PriorityBand.GREEN,
    ]


def test_missing_evidence_never_receives_an_imputed_score() -> None:
    incomplete = _criteria("problem-a", 3)
    incomplete = incomplete.model_copy(
        update={
            "criteria": [
                *incomplete.criteria[:3],
                CriterionAssessment(criterion=CriterionName.FEASIBILITY),
            ]
        }
    )

    status, results = calculate_prioritization(
        run_id="run",
        problem_ids=["problem-a"],
        criteria_by_problem=[incomplete],
        rubric_version="synthetic-rubric-v1",
        band_rules=PriorityBandRules(
            red_min=Decimal("70"), yellow_min=Decimal("40"), version="bands-v1"
        ),
    )

    assert status is DiagnosticStatus.PENDING_EVIDENCE
    assert results[0].priority_score is None
    assert results[0].rank is None
    assert results[0].coverage == Decimal("0.75")


def test_missing_methodology_stays_explicitly_pending() -> None:
    status, results = calculate_prioritization(
        run_id="run",
        problem_ids=["problem-a"],
        criteria_by_problem=[],
        rubric_version=None,
        band_rules=None,
    )

    assert status is DiagnosticStatus.PENDING_METHODOLOGY
    assert results[0].priority_score is None
    assert results[0].coverage == Decimal("0.00")
