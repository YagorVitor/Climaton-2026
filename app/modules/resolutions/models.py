"""Versioned private resolution, report, and worker contracts."""

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.modules.action_plans.models import ActionPlanStepRecord
from app.modules.chat.models import ChatHistoryItem
from app.modules.questionnaires.models import (
    QuestionnaireAnswer,
    QuestionnaireContextSnapshot,
    QuestionnaireQuestion,
)


class StrictModel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class OfficialReferenceType(StrEnum):
    IDENTIFIER = "IDENTIFIER"
    HTTPS_URL = "HTTPS_URL"


class ResolutionReportStatus(StrEnum):
    PENDING = "PENDING"
    RUNNING = "RUNNING"
    READY = "READY"
    FAILED = "FAILED"


class ResolutionPublicationStatus(StrEnum):
    PRIVATE = "PRIVATE"


class ResolutionStatement(StrictModel):
    responsible_agency_name: str = Field(min_length=2, max_length=300)
    completion_description: str = Field(min_length=10, max_length=8_000)
    official_document_reference: str = Field(min_length=2, max_length=1_000)
    official_reference_type: OfficialReferenceType


class ResolutionPlanSnapshot(StrictModel):
    objective: str = Field(min_length=1, max_length=2_000)
    rationale: str = Field(min_length=1, max_length=4_000)
    assumptions: list[str] = Field(max_length=20)
    source_ids: list[str] = Field(min_length=1, max_length=50)
    steps: list[ActionPlanStepRecord] = Field(min_length=1, max_length=20)


class ResolutionReportInput(StrictModel):
    resolution_id: str
    action_plan_id: str
    questionnaire_id: str
    problem_id: str
    context: QuestionnaireContextSnapshot
    questions: list[QuestionnaireQuestion] = Field(min_length=5, max_length=5)
    answers: list[QuestionnaireAnswer] = Field(min_length=5, max_length=5)
    plan: ResolutionPlanSnapshot
    chat_history: list[ChatHistoryItem] = Field(max_length=400)
    statement: ResolutionStatement
    allowed_source_ids: list[str] = Field(min_length=1, max_length=50)


class ResolutionReportOutput(StrictModel):
    resolution_id: str
    action_plan_id: str
    problem_id: str
    title: str = Field(min_length=1, max_length=300)
    executive_summary: str = Field(min_length=1, max_length=4_000)
    problem_context: str = Field(min_length=1, max_length=4_000)
    actions_reported: list[str] = Field(min_length=1, max_length=30)
    outcomes_reported: list[str] = Field(max_length=30)
    pending_verifications: list[str] = Field(min_length=1, max_length=30)
    source_ids: list[str] = Field(min_length=1, max_length=50)

    @model_validator(mode="after")
    def report_lists_must_not_repeat_values(self) -> "ResolutionReportOutput":
        for values in (
            self.actions_reported,
            self.outcomes_reported,
            self.pending_verifications,
            self.source_ids,
        ):
            if len(values) != len(set(values)):
                raise ValueError("resolution report lists must not contain duplicates")
        return self


class ResolutionRecord(StrictModel):
    id: str
    action_plan_id: str
    questionnaire_id: str
    problem_id: str
    manager_id: str
    chat_session_id: str | None = None
    statement: ResolutionStatement
    input_hash: str
    idempotency_key_hash: str
    report_status: ResolutionReportStatus
    report: ResolutionReportOutput | None = None
    model: str
    prompt_version: str
    schema_version: str
    report_disclaimer: str
    publication_status: ResolutionPublicationStatus = ResolutionPublicationStatus.PRIVATE
    job_id: str | None = None
    ai_run_ids: list[str] = Field(default_factory=list, max_length=2)
    generation_error_code: str | None = None
    created_at: datetime
    updated_at: datetime
    reported_at: datetime

    @model_validator(mode="after")
    def ready_report_requires_output(self) -> "ResolutionRecord":
        if (self.report_status is ResolutionReportStatus.READY) != (self.report is not None):
            raise ValueError("ready resolution report status must match persisted output")
        return self


class ResolutionReportJobRecord(StrictModel):
    id: str
    resolution_id: str
    input_hash: str
    status: ResolutionReportStatus
    attempts: int = Field(ge=0, le=2)
    max_attempts: int = Field(default=2, ge=1, le=2)
    lease_until: datetime | None = None
    error_code: str | None = None
    created_at: datetime
    updated_at: datetime


class ResolutionReservation(StrictModel):
    resolution: ResolutionRecord
    created: bool
