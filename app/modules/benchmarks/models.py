"""Versioned review, AI similarity, map-point, and institutional-contact contracts."""

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.modules.auth.models import Sector
from app.modules.problems.models import GeoPoint

BENCHMARK_SIMILARITY_POLICY_VERSION = "ai-contextual-similarity-v1"
BENCHMARK_PUBLIC_SUMMARY = (
    "Existe um caso institucional semelhante aprovado para intercâmbio entre gestores."
)


class StrictModel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class BenchmarkStatus(StrEnum):
    PENDING_REVIEW = "PENDING_REVIEW"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"


class BenchmarkReviewDecision(StrEnum):
    APPROVE = "APPROVE"
    REJECT = "REJECT"


class BenchmarkCaseRecord(StrictModel):
    id: str
    resolution_id: str
    problem_id: str
    manager_id: str
    axis_name: str
    component_identifier: str
    item_identifier: str
    sector: Sector
    jurisdiction_city: str
    jurisdiction_state: str = Field(min_length=2, max_length=2)
    similarity_policy_version: str = BENCHMARK_SIMILARITY_POLICY_VERSION
    public_summary: str = BENCHMARK_PUBLIC_SUMMARY
    marker_color: str = "PURPLE"
    institutional_contact_label: str = Field(min_length=2, max_length=300)
    institutional_contact_email: EmailStr
    publication_authorized: bool
    contact_authorized: bool
    status: BenchmarkStatus
    review_comment: str | None = Field(default=None, max_length=1_000)
    reviewed_by: str | None = None
    reviewed_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class BenchmarkTargetProblem(StrictModel):
    is_demonstration: bool = False
    problem_id: str
    axis_name: str
    component_identifier: str
    item_identifier: str
    source_description: str = Field(min_length=1, max_length=8_000)
    sector: Sector


class BenchmarkSimilarityCandidate(StrictModel):
    is_demonstration: bool = False
    benchmark_case_id: str
    axis_name: str
    component_identifier: str
    item_identifier: str
    sector: Sector
    report_title: str = Field(min_length=1, max_length=300)
    problem_context: str = Field(min_length=1, max_length=4_000)
    actions_reported: list[str] = Field(min_length=1, max_length=30)
    outcomes_reported: list[str] = Field(max_length=30)


class BenchmarkSimilarityInput(StrictModel):
    target: BenchmarkTargetProblem
    candidates: list[BenchmarkSimilarityCandidate] = Field(min_length=1, max_length=50)


class BenchmarkSimilarityMatch(StrictModel):
    benchmark_case_id: str
    similar: bool
    confidence: float = Field(ge=0, le=1)
    explanation: str = Field(min_length=1, max_length=1_000)
    case_title: str | None = Field(default=None, min_length=1, max_length=140)
    case_summary: str | None = Field(default=None, min_length=1, max_length=900)


class BenchmarkSimilarityOutput(StrictModel):
    matches: list[BenchmarkSimilarityMatch] = Field(min_length=1, max_length=50)


class BenchmarkNarrativeMatch(BenchmarkSimilarityMatch):
    """V2 generation requires concrete text; persisted V1 records remain readable."""

    case_title: str = Field(min_length=1, max_length=140)
    case_summary: str = Field(min_length=1, max_length=900)


class BenchmarkNarrativeOutput(StrictModel):
    matches: list[BenchmarkNarrativeMatch] = Field(min_length=1, max_length=50)


class SimilarBenchmarkCase(StrictModel):
    case: BenchmarkCaseRecord
    confidence: float = Field(ge=0, le=1)
    explanation: str = Field(min_length=1, max_length=1_000)
    case_title: str | None = Field(default=None, min_length=1, max_length=140)
    case_summary: str | None = Field(default=None, min_length=1, max_length=900)
    ai_run_id: str
    position: GeoPoint | None = None


class PublicBenchmarkMapPoint(StrictModel):
    """Reviewed case positioned at an approved regional centroid only."""

    case: BenchmarkCaseRecord
    position: GeoPoint | None = None
