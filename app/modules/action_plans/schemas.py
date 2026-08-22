"""Authenticated manager HTTP contracts for action plans."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.modules.action_plans.models import (
    ActionPlanDecision,
    ActionPlanJobStatus,
    ActionPlanRecord,
    ActionPlanState,
    ActionPlanStepRecord,
)


class ActionPlanDecisionRequest(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    decision: ActionPlanDecision
    review_comment: str | None = Field(default=None, max_length=1_000)


class ActionPlanStepUpdateRequest(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    completed: Literal[True]


class ActionPlanResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str
    questionnaire_id: str
    problem_id: str
    state: ActionPlanState
    job_id: str | None
    job_status: ActionPlanJobStatus | None
    generation_error_code: str | None
    objective: str | None
    rationale: str | None
    assumptions: list[str]
    source_ids: list[str]
    disclaimer: str
    steps: list[ActionPlanStepRecord]
    completed_steps: int
    total_steps: int
    progress_percent: int = Field(ge=0, le=100)
    model: str
    prompt_version: str
    schema_version: str
    review_comment: str | None
    resolution_id: str | None
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_record(cls, record: ActionPlanRecord) -> "ActionPlanResponse":
        progress = (record.completed_steps * 100) // record.total_steps if record.total_steps else 0
        return cls(
            id=record.id,
            questionnaire_id=record.questionnaire_id,
            problem_id=record.problem_id,
            state=record.state,
            job_id=record.job_id,
            job_status=record.job_status,
            generation_error_code=record.generation_error_code,
            objective=record.objective,
            rationale=record.rationale,
            assumptions=record.assumptions,
            source_ids=record.source_ids,
            disclaimer=record.disclaimer,
            steps=record.steps,
            completed_steps=record.completed_steps,
            total_steps=record.total_steps,
            progress_percent=progress,
            model=record.model,
            prompt_version=record.prompt_version,
            schema_version=record.schema_version,
            review_comment=record.review_comment,
            resolution_id=record.resolution_id,
            created_at=record.created_at,
            updated_at=record.updated_at,
        )
