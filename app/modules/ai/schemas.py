"""Strict, source-bound input and output contracts for diagnostic AI."""

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.modules.auth.models import Sector
from app.modules.problems.models import CriterionName


class StrictModel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class DiagnosticEvidence(StrictModel):
    source_id: str = Field(min_length=1, max_length=200)
    source_type: str = Field(min_length=1, max_length=100)
    source_version: str = Field(min_length=1, max_length=200)
    content: str = Field(min_length=1, max_length=8_000)


class CriterionRubric(StrictModel):
    criterion: CriterionName
    guidance: str = Field(min_length=1, max_length=4_000)


class DiagnosticRubric(StrictModel):
    version: str = Field(min_length=1, max_length=200)
    criteria: list[CriterionRubric] = Field(min_length=4, max_length=4)

    @model_validator(mode="after")
    def require_each_criterion_once(self) -> "DiagnosticRubric":
        if {item.criterion for item in self.criteria} != set(CriterionName):
            raise ValueError("the rubric must define all four criteria exactly once")
        return self


class DiagnosticProblemContext(StrictModel):
    problem_id: str
    sector: Sector
    jurisdiction_city: str
    jurisdiction_state: str = Field(min_length=2, max_length=2)
    axis_name: str
    component_identifier: str
    item_identifier: str
    maturity_status: str


class DiagnosticModelInput(StrictModel):
    problem: DiagnosticProblemContext
    rubric: DiagnosticRubric
    evidence: list[DiagnosticEvidence] = Field(min_length=1, max_length=50)

    @model_validator(mode="after")
    def evidence_ids_must_be_unique(self) -> "DiagnosticModelInput":
        source_ids = [item.source_id for item in self.evidence]
        if len(source_ids) != len(set(source_ids)):
            raise ValueError("evidence source IDs must be unique")
        return self


class ModelCriterionSuggestion(StrictModel):
    criterion: CriterionName
    score: int | None = Field(ge=0, le=5)
    explanation: str = Field(min_length=1, max_length=2_000)
    source_ids: list[str] = Field(max_length=50)
    confidence: float = Field(ge=0, le=1)

    @model_validator(mode="after")
    def scored_criterion_requires_evidence(self) -> "ModelCriterionSuggestion":
        if self.score is not None and not self.source_ids:
            raise ValueError("a scored criterion must cite at least one source")
        if len(self.source_ids) != len(set(self.source_ids)):
            raise ValueError("criterion source IDs must be unique")
        return self


class DiagnosticModelOutput(StrictModel):
    problem_id: str
    criteria: list[ModelCriterionSuggestion] = Field(min_length=4, max_length=4)

    @model_validator(mode="after")
    def require_each_criterion_once(self) -> "DiagnosticModelOutput":
        if {item.criterion for item in self.criteria} != set(CriterionName):
            raise ValueError("the model must return all four criteria exactly once")
        return self
