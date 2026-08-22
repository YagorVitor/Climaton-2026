"""Versioned structured plan, job, transition, and progress contracts."""

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.modules.questionnaires.models import (
    QuestionnaireAnswer,
    QuestionnaireContextSnapshot,
    QuestionnaireQuestion,
)


class StrictModel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class ActionPlanState(StrEnum):
    DRAFT = "DRAFT"
    QUESTIONNAIRE_PENDING = "QUESTIONNAIRE_PENDING"
    GENERATING = "GENERATING"
    READY = "READY"
    PLAN_REVIEW = "PLAN_REVIEW"
    REJECTED = "REJECTED"
    ACCEPTED = "ACCEPTED"
    IN_PROGRESS = "IN_PROGRESS"
    AWAITING_EVIDENCE = "AWAITING_EVIDENCE"
    COMPLETED_REPORTED = "COMPLETED_REPORTED"


class ActionPlanJobStatus(StrEnum):
    PENDING = "PENDING"
    RUNNING = "RUNNING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"


class ActionPlanDecision(StrEnum):
    ACCEPT = "ACCEPT"
    REJECT = "REJECT"


class ActionPlanStepDraft(StrictModel):
    id: str = Field(min_length=1, max_length=80, pattern=r"^step_[1-9][0-9]*$")
    order: int = Field(ge=1, le=20)
    title: str = Field(min_length=1, max_length=300)
    description: str = Field(min_length=1, max_length=2_000)
    suggested_responsible_role: str = Field(min_length=1, max_length=300)
    relative_deadline: str = Field(min_length=1, max_length=300)
    dependencies: list[str] = Field(max_length=20)
    risks: list[str] = Field(max_length=20)
    resources: list[str] = Field(max_length=20)
    execution_indicator: str = Field(min_length=1, max_length=500)
    outcome_indicator: str = Field(min_length=1, max_length=500)
    source_ids: list[str] = Field(min_length=1, max_length=50)

    @model_validator(mode="after")
    def lists_must_not_repeat_values(self) -> "ActionPlanStepDraft":
        for values in (self.dependencies, self.risks, self.resources, self.source_ids):
            if len(values) != len(set(values)):
                raise ValueError("plan step lists must not contain duplicates")
        return self


class ActionPlanModelOutput(StrictModel):
    action_plan_id: str
    questionnaire_id: str
    problem_id: str
    objective: str = Field(min_length=1, max_length=2_000)
    rationale: str = Field(min_length=1, max_length=4_000)
    assumptions: list[str] = Field(max_length=20)
    source_ids: list[str] = Field(min_length=1, max_length=50)
    steps: list[ActionPlanStepDraft] = Field(min_length=1, max_length=20)

    @model_validator(mode="after")
    def steps_must_be_ordered_and_dependencies_must_point_back(self) -> "ActionPlanModelOutput":
        if len(self.assumptions) != len(set(self.assumptions)):
            raise ValueError("plan assumptions must be unique")
        if len(self.source_ids) != len(set(self.source_ids)):
            raise ValueError("plan source IDs must be unique")
        expected_orders = list(range(1, len(self.steps) + 1))
        if [step.order for step in self.steps] != expected_orders:
            raise ValueError("plan step order must be contiguous and start at one")
        expected_ids = [f"step_{order}" for order in expected_orders]
        if [step.id for step in self.steps] != expected_ids:
            raise ValueError("plan step IDs must match their order")
        seen: set[str] = set()
        for step in self.steps:
            if not set(step.dependencies).issubset(seen):
                raise ValueError("plan dependencies must reference earlier steps")
            seen.add(step.id)
        return self


class ActionPlanModelInput(StrictModel):
    action_plan_id: str
    questionnaire_id: str
    problem_id: str
    context: QuestionnaireContextSnapshot
    questions: list[QuestionnaireQuestion] = Field(min_length=5, max_length=5)
    answers: list[QuestionnaireAnswer] = Field(min_length=5, max_length=5)

    @model_validator(mode="after")
    def answers_must_reference_each_question_once(self) -> "ActionPlanModelInput":
        question_ids = [question.id for question in self.questions]
        answer_ids = [answer.question_id for answer in self.answers]
        if answer_ids != question_ids:
            raise ValueError("action-plan answers must follow the five questionnaire questions")
        valid_options = {
            question.id: {option.id for option in question.options} for question in self.questions
        }
        if any(
            answer.option_id not in valid_options[answer.question_id] for answer in self.answers
        ):
            raise ValueError("action-plan answers must reference available options")
        return self


class ActionPlanStepRecord(ActionPlanStepDraft):
    completed: bool = False
    completed_at: datetime | None = None


class ActionPlanTransition(StrictModel):
    from_state: ActionPlanState | None
    to_state: ActionPlanState
    actor_type: str = Field(pattern=r"^(system|manager)$")
    actor_id: str | None = None
    reason: str | None = Field(default=None, max_length=1_000)
    created_at: datetime


class ActionPlanRecord(StrictModel):
    id: str
    questionnaire_id: str
    problem_id: str
    manager_id: str
    state: ActionPlanState
    model: str
    prompt_version: str
    schema_version: str
    disclaimer_version: str
    disclaimer: str
    input_hash: str | None = None
    objective: str | None = None
    rationale: str | None = None
    assumptions: list[str] = Field(default_factory=list, max_length=20)
    source_ids: list[str] = Field(default_factory=list, max_length=50)
    steps: list[ActionPlanStepRecord] = Field(default_factory=list, max_length=20)
    completed_steps: int = Field(default=0, ge=0)
    total_steps: int = Field(default=0, ge=0)
    job_id: str | None = None
    job_status: ActionPlanJobStatus | None = None
    ai_run_ids: list[str] = Field(default_factory=list, max_length=2)
    generation_error_code: str | None = None
    review_comment: str | None = Field(default=None, max_length=1_000)
    resolution_id: str | None = None
    transitions: list[ActionPlanTransition] = Field(min_length=2, max_length=12)
    created_at: datetime
    updated_at: datetime

    @model_validator(mode="after")
    def progress_must_match_steps(self) -> "ActionPlanRecord":
        if self.total_steps != len(self.steps):
            raise ValueError("action-plan total must match persisted steps")
        if self.completed_steps != sum(step.completed for step in self.steps):
            raise ValueError("action-plan completed count must match persisted steps")
        return self


class ActionPlanJobRecord(StrictModel):
    id: str
    action_plan_id: str
    input_hash: str
    status: ActionPlanJobStatus
    attempts: int = Field(ge=0, le=2)
    max_attempts: int = Field(default=2, ge=1, le=2)
    lease_until: datetime | None = None
    error_code: str | None = None
    created_at: datetime
    updated_at: datetime


class ActionPlanReservation(StrictModel):
    action_plan: ActionPlanRecord
    created: bool
