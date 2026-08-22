"""Authenticated manager diagnostic API contracts."""

from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from app.modules.auth.models import Sector
from app.modules.problems.models import (
    CriterionAssessment,
    DiagnosticStatus,
    GeoPoint,
    GeospatialContextStatus,
    JurisdictionScope,
    PriorityBand,
    PriorityBandRules,
    ProblemRecord,
    ProblemSelection,
    RegionalGeometry,
    SourceReference,
)


class RankedProblemResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str
    rank: int
    axis_name: str
    component_identifier: str
    item_identifier: str
    description: str
    maturity_status: str
    source_score_value: Decimal | None
    priority_score: Decimal
    priority_band: PriorityBand
    coverage: Decimal
    confidence: Decimal | None
    criteria: list[CriterionAssessment]
    source: SourceReference
    jurisdiction: JurisdictionScope
    sector_context_status: str
    is_top_three: bool
    is_recommended: bool


class DiagnosticResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    status: DiagnosticStatus
    prioritization_run_id: str | None
    run_version: str | None
    input_hash: str | None
    rubric_version: str | None
    weights_version: str | None
    band_rules: PriorityBandRules | None
    sector: Sector
    recommended_problem_id: str | None
    items: list[RankedProblemResponse]
    next_cursor: str | None = None


class ProblemDetailResponse(RankedProblemResponse):
    pass


class SelectionRequest(BaseModel):
    problem_id: str
    selection_reason: str | None = Field(default=None, max_length=1_000)


class SelectionResponse(BaseModel):
    selection: ProblemSelection


class RegionalScopeResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    region_id: str | None
    region_name: str
    region_type: str
    country_code: str = "BR"
    state_code: str
    city: str
    mapping_version: str | None


class RegionalMetricsResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    candidate_count: int = Field(ge=0)
    ranked_count: int = Field(ge=0)
    top_three_count: int = Field(ge=0, le=3)
    high_priority_count: int = Field(ge=0)
    medium_priority_count: int = Field(ge=0)
    lower_priority_count: int = Field(ge=0)
    complete_coverage_count: int = Field(ge=0)
    confidence_available_count: int = Field(ge=0)


class RegionalPriorityCluster(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str
    position: GeoPoint
    ranked_problem_count: int = Field(ge=1)
    high_priority_count: int = Field(ge=0)
    medium_priority_count: int = Field(ge=0)
    lower_priority_count: int = Field(ge=0)
    top_problem_ids: list[str] = Field(max_length=3)


class ManagerGeospatialContextResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    status: GeospatialContextStatus
    diagnostic_status: DiagnosticStatus
    prioritization_run_id: str | None
    run_version: str | None
    scope: RegionalScopeResponse
    geometry: RegionalGeometry | None
    metrics: RegionalMetricsResponse
    priority_clusters: list[RegionalPriorityCluster]
    physical_problem_points_available: bool = False


def ranked_problem_response(
    *,
    problem: ProblemRecord,
    rank: int,
    priority_score: Decimal,
    priority_band: PriorityBand,
    coverage: Decimal,
    confidence: Decimal | None,
    criteria: list[CriterionAssessment],
    top_problem_ids: list[str],
    recommended_problem_id: str | None,
) -> RankedProblemResponse:
    return RankedProblemResponse(
        id=problem.id,
        rank=rank,
        axis_name=problem.axis_name,
        component_identifier=problem.component_identifier,
        item_identifier=problem.item_identifier,
        description=problem.source_description,
        maturity_status=problem.maturity_status.value,
        source_score_value=problem.source_score_value,
        priority_score=priority_score,
        priority_band=priority_band,
        coverage=coverage,
        confidence=confidence,
        criteria=criteria,
        source=problem.source,
        jurisdiction=problem.jurisdiction,
        sector_context_status=problem.sector_context_status,
        is_top_three=problem.id in top_problem_ids,
        is_recommended=problem.id == recommended_problem_id,
    )
