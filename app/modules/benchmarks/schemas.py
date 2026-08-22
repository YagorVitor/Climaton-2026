"""HTTP contracts for benchmark consent, review, purple points, and manager contact."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.modules.benchmarks.models import (
    BenchmarkCaseRecord,
    BenchmarkReviewDecision,
    BenchmarkStatus,
)
from app.modules.problems.models import GeoPoint


class BenchmarkSubmissionRequest(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    publication_authorized: Literal[True]
    contact_authorized: Literal[True]
    institutional_contact_label: str = Field(min_length=2, max_length=300)
    institutional_contact_email: EmailStr


class BenchmarkReviewRequest(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    decision: BenchmarkReviewDecision
    review_comment: str | None = Field(default=None, max_length=1_000)


class BenchmarkCaseResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str
    resolution_id: str
    problem_id: str
    status: BenchmarkStatus
    marker_color: str
    public_summary: str
    institutional_contact_label: str
    institutional_contact_email: EmailStr
    created_at: datetime
    reviewed_at: datetime | None

    @classmethod
    def from_record(cls, record: BenchmarkCaseRecord) -> "BenchmarkCaseResponse":
        return cls(**record.model_dump(include=set(cls.model_fields)))


class BenchmarkManagerItem(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str
    marker_color: str
    public_summary: str
    jurisdiction_city: str
    jurisdiction_state: str
    sector: str
    institutional_contact_label: str
    institutional_contact_email: EmailStr
    similarity_policy_version: str
    similarity_confidence: float = Field(ge=0, le=1)
    similarity_explanation: str
    similarity_ai_run_id: str


class BenchmarkManagerListResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    items: list[BenchmarkManagerItem]


class BenchmarkPublicPoint(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str
    marker_color: str
    public_summary: str
    jurisdiction_city: str
    jurisdiction_state: str
    axis_name: str
    component_identifier: str
    item_identifier: str
    position: GeoPoint | None = None


class BenchmarkPublicListResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    items: list[BenchmarkPublicPoint]
