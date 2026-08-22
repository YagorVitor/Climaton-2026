"""Pure priority formula, completeness checks, ordering, and bands."""

from decimal import ROUND_HALF_UP, Decimal
from uuid import uuid4

from app.modules.problems.models import (
    CriterionName,
    DiagnosticStatus,
    PrioritizationResult,
    PriorityBand,
    PriorityBandRules,
    ProblemCriteriaInput,
)

WEIGHTS_VERSION = "climaton-priority-weights-v1"
_WEIGHTS = {
    CriterionName.IMPACT: Decimal("0.30"),
    CriterionName.URGENCY: Decimal("0.25"),
    CriterionName.GOVERNABILITY: Decimal("0.25"),
    CriterionName.FEASIBILITY: Decimal("0.20"),
}
_HUNDREDTH = Decimal("0.01")


def _band(score: Decimal, rules: PriorityBandRules) -> PriorityBand:
    if score >= rules.red_min:
        return PriorityBand.RED
    if score >= rules.yellow_min:
        return PriorityBand.YELLOW
    return PriorityBand.GREEN


def calculate_prioritization(
    *,
    run_id: str,
    problem_ids: list[str],
    criteria_by_problem: list[ProblemCriteriaInput],
    rubric_version: str | None,
    band_rules: PriorityBandRules | None,
) -> tuple[DiagnosticStatus, list[PrioritizationResult]]:
    """Calculate only complete inputs; never impute or rescale missing evidence."""

    criteria_lookup = {item.problem_id: item.criteria for item in criteria_by_problem}
    results: list[PrioritizationResult] = []
    all_complete = bool(problem_ids) and rubric_version is not None and band_rules is not None

    for problem_id in problem_ids:
        criteria = criteria_lookup.get(problem_id, [])
        known = [criterion for criterion in criteria if criterion.score is not None]
        coverage = (Decimal(len(known)) / Decimal(4)).quantize(_HUNDREDTH)
        confidence = min(
            (criterion.confidence for criterion in known if criterion.confidence is not None),
            default=None,
        )
        complete = len(known) == 4 and len(criteria) == 4
        all_complete = all_complete and complete

        weighted_score: Decimal | None = None
        priority_score: Decimal | None = None
        priority_band: PriorityBand | None = None
        if complete and rubric_version is not None and band_rules is not None:
            weighted_score = sum(
                (
                    Decimal(criterion.score) * _WEIGHTS[criterion.criterion]
                    for criterion in criteria
                    if criterion.score is not None
                ),
                start=Decimal(0),
            ).quantize(_HUNDREDTH, rounding=ROUND_HALF_UP)
            priority_score = (weighted_score / Decimal(5) * Decimal(100)).quantize(
                _HUNDREDTH, rounding=ROUND_HALF_UP
            )
            priority_band = _band(priority_score, band_rules)

        results.append(
            PrioritizationResult(
                id=str(uuid4()),
                prioritization_run_id=run_id,
                problem_id=problem_id,
                criteria=criteria,
                weighted_score=weighted_score,
                priority_score=priority_score,
                priority_band=priority_band,
                coverage=coverage,
                confidence=confidence,
            )
        )

    if rubric_version is None or band_rules is None:
        return DiagnosticStatus.PENDING_METHODOLOGY, results
    if not all_complete:
        return DiagnosticStatus.PENDING_EVIDENCE, results

    ordered = sorted(
        results,
        key=lambda result: (
            -(result.priority_score or Decimal(0)),
            result.problem_id,
        ),
    )
    ranked = [result.model_copy(update={"rank": rank}) for rank, result in enumerate(ordered, 1)]
    return DiagnosticStatus.READY, ranked
