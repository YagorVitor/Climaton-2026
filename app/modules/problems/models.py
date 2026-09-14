"""Versioned problem and prioritization domain contracts."""

from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.modules.auth.models import Sector
from app.modules.climate_data.schemas import ScoreClassification


class DiagnosticStatus(StrEnum):
    PENDING_CONFIGURATION = "PENDING_CONFIGURATION"
    PENDING_METHODOLOGY = "PENDING_METHODOLOGY"
    PENDING_EVIDENCE = "PENDING_EVIDENCE"
    READY = "READY"


class GeospatialContextStatus(StrEnum):
    PENDING_CONFIGURATION = "PENDING_CONFIGURATION"
    PENDING_DIAGNOSTIC = "PENDING_DIAGNOSTIC"
    PENDING_GEOMETRY = "PENDING_GEOMETRY"
    READY = "READY"


class PriorityBand(StrEnum):
    RED = "RED"
    YELLOW = "YELLOW"
    GREEN = "GREEN"


class CriterionName(StrEnum):
    IMPACT = "IMPACT"
    URGENCY = "URGENCY"
    GOVERNABILITY = "GOVERNABILITY"
    FEASIBILITY = "FEASIBILITY"


class CriterionAuthor(StrEnum):
    RULE = "rule"
    MODEL = "model"
    HUMAN = "human"


Coordinate = Annotated[float, Field(strict=True, allow_inf_nan=False)]

BRAZIL_LONGITUDE_RANGE = (-79.8, -28.5)
BRAZIL_LATITUDE_RANGE = (-35.8, 8.5)


def _valid_brazil_position(position: tuple[float, float]) -> bool:
    longitude, latitude = position
    return (
        BRAZIL_LONGITUDE_RANGE[0] <= longitude <= BRAZIL_LONGITUDE_RANGE[1]
        and BRAZIL_LATITUDE_RANGE[0] <= latitude <= BRAZIL_LATITUDE_RANGE[1]
    )


class GeoPoint(BaseModel):
    """GeoJSON point with an explicit longitude/latitude order."""

    model_config = ConfigDict(frozen=True)

    type: Literal["Point"] = "Point"
    coordinates: tuple[Coordinate, Coordinate]

    @model_validator(mode="after")
    def position_must_be_in_brazil(self) -> "GeoPoint":
        if not _valid_brazil_position(self.coordinates):
            raise ValueError("coordinates must be [longitude, latitude] inside Brazil bounds")
        return self


class GeoBoundingBox(BaseModel):
    """West, south, east and north bounds for a versioned regional geometry."""

    model_config = ConfigDict(frozen=True)

    coordinates: tuple[Coordinate, Coordinate, Coordinate, Coordinate]

    @model_validator(mode="after")
    def bounds_must_be_ordered_and_in_brazil(self) -> "GeoBoundingBox":
        west, south, east, north = self.coordinates
        if west >= east or south >= north:
            raise ValueError("bounding box must be ordered as west, south, east, north")
        if not _valid_brazil_position((west, south)) or not _valid_brazil_position((east, north)):
            raise ValueError("bounding box must be inside Brazil bounds")
        return self

    def contains(self, position: tuple[float, float]) -> bool:
        west, south, east, north = self.coordinates
        longitude, latitude = position
        return west <= longitude <= east and south <= latitude <= north


class GeoPolygon(BaseModel):
    """GeoJSON Polygon whose rings are closed, finite and scoped to Brazil."""

    model_config = ConfigDict(frozen=True)

    type: Literal["Polygon"] = "Polygon"
    coordinates: list[list[tuple[Coordinate, Coordinate]]] = Field(min_length=1)

    @model_validator(mode="after")
    def rings_must_be_valid(self) -> "GeoPolygon":
        for ring in self.coordinates:
            if len(ring) < 4 or ring[0] != ring[-1]:
                raise ValueError("polygon rings must contain at least four positions and be closed")
            for index, position in enumerate(ring):
                if not _valid_brazil_position(position):
                    raise ValueError("polygon positions must use longitude/latitude inside Brazil")
                if index > 0 and index < len(ring) - 1 and position == ring[index - 1]:
                    raise ValueError("polygon rings cannot contain consecutive duplicate positions")
        return self


class GeoMultiPolygon(BaseModel):
    """GeoJSON MultiPolygon for territorial units with disconnected areas."""

    model_config = ConfigDict(frozen=True)

    type: Literal["MultiPolygon"] = "MultiPolygon"
    coordinates: list[list[list[tuple[Coordinate, Coordinate]]]] = Field(min_length=1)

    @model_validator(mode="after")
    def polygons_must_be_valid(self) -> "GeoMultiPolygon":
        for polygon in self.coordinates:
            GeoPolygon(coordinates=polygon)
        return self


class RegionalGeometry(BaseModel):
    """Versioned geometry supplied explicitly during problem materialization."""

    model_config = ConfigDict(frozen=True)

    centroid: GeoPoint
    bounding_box: GeoBoundingBox
    boundary: GeoPolygon | GeoMultiPolygon | None = Field(default=None, discriminator="type")
    source_id: str = Field(min_length=1, max_length=200)
    source_version: str = Field(min_length=1, max_length=100)

    @model_validator(mode="after")
    def geometry_must_be_in_its_bounds(self) -> "RegionalGeometry":
        if not self.bounding_box.contains(self.centroid.coordinates):
            raise ValueError("regional centroid must be inside its bounding box")
        if self.boundary is not None:
            polygons = (
                [self.boundary.coordinates]
                if isinstance(self.boundary, GeoPolygon)
                else self.boundary.coordinates
            )
            for ring in (ring for polygon in polygons for ring in polygon):
                if any(not self.bounding_box.contains(position) for position in ring):
                    raise ValueError("regional boundary must be inside its bounding box")
        return self


class JurisdictionScope(BaseModel):
    model_config = ConfigDict(frozen=True)

    entity_id: str
    entity_name: str
    entity_type: str
    city: str
    state: str = Field(min_length=2, max_length=2)
    mapping_version: str
    regional_geometry: RegionalGeometry | None = None


class SourceReference(BaseModel):
    model_config = ConfigDict(frozen=True)

    source_type: str = "climate_assessment"
    data_import_id: str
    climate_assessment_id: str
    assessment_item_id: str | None
    source_record_number: int = Field(ge=1)
    assessment_version: str


class ProblemRecord(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str
    materialization_run_id: str
    data_import_id: str
    jurisdiction: JurisdictionScope
    axis_name: str
    component_identifier: str
    item_identifier: str
    source_description: str
    maturity_status: ScoreClassification
    source_score_value: Decimal | None
    sector: None = None
    sector_context_status: str = "UNAVAILABLE_IN_SOURCE"
    source: SourceReference
    created_at: datetime


class ClimateAssessmentSource(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str
    data_import_id: str
    assessment_item_id: str | None
    source_record_number: int
    assessment_version: str
    entity_id: str | None
    entity_name: str
    entity_type: str
    axis_name: str
    component_identifier: str
    item_identifier: str
    score_classification: ScoreClassification | None
    score_value: Decimal | None
    assessment_comment: str | None
    confidentiality_status: str
    is_consolidated: bool


class PublicAssessmentAggregate(BaseModel):
    """Public maturity counts for one entity in the latest completed import."""

    model_config = ConfigDict(frozen=True)

    data_import_id: str
    entity_id: str
    entity_name: str
    entity_type: str
    assessment_version: str
    item_count: int = Field(ge=1)
    evaluated_count: int = Field(ge=0)
    maturity_counts: dict[ScoreClassification, int]


class ProblemDraft(BaseModel):
    model_config = ConfigDict(frozen=True)

    jurisdiction: JurisdictionScope
    axis_name: str
    component_identifier: str
    item_identifier: str
    source_description: str
    maturity_status: ScoreClassification
    source_score_value: Decimal | None
    source: SourceReference


class MaterializationSpec(BaseModel):
    model_config = ConfigDict(frozen=True)

    data_import_id: str
    entity_id: str
    jurisdiction_city: str
    jurisdiction_state: str = Field(min_length=2, max_length=2)
    mapping_version: str
    included_classifications: list[ScoreClassification] = Field(min_length=1)
    rule_version: str
    regional_geometry: RegionalGeometry | None = None

    @model_validator(mode="after")
    def classifications_must_be_unique(self) -> "MaterializationSpec":
        if len(set(self.included_classifications)) != len(self.included_classifications):
            raise ValueError("included classifications must be unique")
        return self


class MaterializationReport(BaseModel):
    model_config = ConfigDict(frozen=True)

    examined_records: int = Field(ge=0)
    candidates_created: int = Field(ge=0)
    ignored_records: int = Field(ge=0)
    ignored_by_reason: dict[str, int]


class MaterializationRun(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str
    spec: MaterializationSpec
    jurisdiction: JurisdictionScope
    report: MaterializationReport
    created_at: datetime
    already_materialized: bool = False


class CriterionAssessment(BaseModel):
    model_config = ConfigDict(frozen=True)

    criterion: CriterionName
    score: int | None = Field(default=None, ge=0, le=5)
    explanation: str | None = Field(default=None, max_length=2_000)
    source_ids: list[str] = Field(default_factory=list)
    author: CriterionAuthor | None = None
    ai_run_id: str | None = None
    confidence: Decimal | None = Field(default=None, ge=0, le=1)

    @model_validator(mode="after")
    def scored_criteria_require_traceability(self) -> "CriterionAssessment":
        if self.score is not None and (
            not self.explanation
            or not self.source_ids
            or self.author is None
            or self.confidence is None
        ):
            raise ValueError(
                "a scored criterion requires explanation, sources, author, and confidence"
            )
        if self.author is CriterionAuthor.MODEL and not self.ai_run_id:
            raise ValueError("model-authored criteria require an AI run identifier")
        if self.author is not CriterionAuthor.MODEL and self.ai_run_id is not None:
            raise ValueError("only model-authored criteria may reference an AI run")
        return self


class ProblemCriteriaInput(BaseModel):
    model_config = ConfigDict(frozen=True)

    problem_id: str
    criteria: list[CriterionAssessment] = Field(min_length=4, max_length=4)

    @model_validator(mode="after")
    def require_each_criterion_once(self) -> "ProblemCriteriaInput":
        if {criterion.criterion for criterion in self.criteria} != set(CriterionName):
            raise ValueError("all four criteria must appear exactly once")
        return self


class PriorityBandRules(BaseModel):
    model_config = ConfigDict(frozen=True)

    red_min: Decimal = Field(ge=0, le=100)
    yellow_min: Decimal = Field(ge=0, le=100)
    version: str

    @model_validator(mode="after")
    def thresholds_must_be_ordered(self) -> "PriorityBandRules":
        if self.red_min <= self.yellow_min:
            raise ValueError("red_min must be greater than yellow_min")
        return self


class PrioritizationSpec(BaseModel):
    model_config = ConfigDict(frozen=True)

    materialization_run_id: str
    sector: Sector
    rubric_version: str | None = None
    band_rules: PriorityBandRules | None = None
    criteria_by_problem: list[ProblemCriteriaInput] = Field(default_factory=list)
    run_version: str


class PrioritizationResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str
    prioritization_run_id: str
    problem_id: str
    criteria: list[CriterionAssessment]
    weighted_score: Decimal | None
    priority_score: Decimal | None
    priority_band: PriorityBand | None
    rank: int | None = Field(default=None, ge=1)
    coverage: Decimal = Field(ge=0, le=1)
    confidence: Decimal | None = Field(default=None, ge=0, le=1)


class PrioritizationRun(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str
    materialization_run_id: str
    jurisdiction: JurisdictionScope
    sector: Sector
    status: DiagnosticStatus
    rubric_version: str | None
    weights_version: str
    band_rules: PriorityBandRules | None
    run_version: str
    input_hash: str
    candidate_count: int = Field(ge=0)
    ranked_count: int = Field(ge=0)
    top_problem_ids: list[str] = Field(max_length=3)
    recommended_problem_id: str | None
    created_at: datetime


class ProblemSelection(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str
    prioritization_run_id: str
    problem_id: str
    manager_id: str
    selected_from_top_three: bool
    selection_reason: str | None = None
    selected_at: datetime


class SelectedProblemContext(BaseModel):
    """Authorized persisted context used to start the next manager workflow."""

    model_config = ConfigDict(frozen=True)

    run: PrioritizationRun
    problem: ProblemRecord
    result: PrioritizationResult
    selection: ProblemSelection
