"""HTTP contracts for benchmark consent, review, purple points, and manager contact."""

from datetime import datetime
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.modules.ai.guardrails import (
    contains_high_risk_instruction,
    contains_obvious_pii,
    contains_url,
)
from app.modules.benchmarks.models import (
    BenchmarkCaseRecord,
    BenchmarkReviewDecision,
    BenchmarkStatus,
)
from app.modules.problems.models import GeoPoint
from app.modules.resolutions.models import ResolutionStatement


class BenchmarkSubmissionRequest(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", str_strip_whitespace=True)

    publication_authorized: Literal[True]
    contact_authorized: Literal[True]
    institutional_contact_label: str = Field(min_length=2, max_length=300)
    institutional_contact_email: EmailStr


class BenchmarkReviewRequest(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    decision: BenchmarkReviewDecision
    review_comment: str | None = Field(default=None, max_length=1_000)
    public_summary: str | None = Field(default=None, min_length=20, max_length=4_000)

    @field_validator("public_summary")
    @classmethod
    def safe_public_summary(cls, value: str | None) -> str | None:
        if value is not None:
            value = value.strip()
            if (
                len(value) < 20
                or contains_obvious_pii(value)
                or contains_url(value)
                or contains_high_risk_instruction(value)
            ):
                raise ValueError("Use um resumo público sem dados pessoais, contatos ou links.")
        return value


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
    def from_record(cls, record: BenchmarkCaseRecord) -> Self:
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
    case_title: str
    case_summary: str
    similarity_ai_run_id: str
    axis_name: str
    position: GeoPoint | None = None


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


class BenchmarkReviewItem(BenchmarkCaseResponse):
    jurisdiction_city: str
    jurisdiction_state: str
    axis_name: str
    publication_authorized: bool
    contact_authorized: bool
    review_comment: str | None


class BenchmarkReviewListResponse(BaseModel):
    items: list[BenchmarkReviewItem]
    next_offset: int | None = None


class BenchmarkReviewDetail(BenchmarkReviewItem):
    position: GeoPoint | None = None
    statement: ResolutionStatement | None = None
    report_title: str | None = None
    problem_context: str | None = None
    actions_reported: list[str] = Field(default_factory=list)
    outcomes_reported: list[str] = Field(default_factory=list)
    pending_verifications: list[str] = Field(default_factory=list)
    source_ids: list[str] = Field(default_factory=list)
    report_ready: bool = False
