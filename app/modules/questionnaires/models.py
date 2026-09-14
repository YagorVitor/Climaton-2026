"""Versioned domain contracts for the structured 5 x 3 questionnaire."""

from datetime import datetime
from decimal import Decimal
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.modules.auth.models import Sector
from app.modules.problems.models import CriterionName, PriorityBand


class StrictModel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class QuestionnaireStatus(StrEnum):
    GENERATING = "GENERATING"
    READY = "READY"
    ANSWERED = "ANSWERED"
    FAILED = "FAILED"


class QuestionnaireOption(StrictModel):
    id: str = Field(min_length=1, max_length=80, pattern=r"^[A-Za-z0-9_-]+$")
    label: str = Field(min_length=1, max_length=500)


class QuestionnaireQuestion(StrictModel):
    id: str = Field(min_length=1, max_length=80, pattern=r"^[A-Za-z0-9_-]+$")
    text: str = Field(min_length=1, max_length=1_000)
    options: list[QuestionnaireOption] = Field(min_length=3, max_length=3)

    @model_validator(mode="after")
    def option_ids_and_labels_must_be_unique(self) -> "QuestionnaireQuestion":
        option_ids = [option.id for option in self.options]
        labels = [option.label.strip().casefold() for option in self.options]
        if len(option_ids) != len(set(option_ids)):
            raise ValueError("option IDs must be unique within a question")
        if len(labels) != len(set(labels)):
            raise ValueError("option labels must be unique within a question")
        return self


class QuestionnaireModelOutput(StrictModel):
    questionnaire_id: str
    problem_id: str
    questions: list[QuestionnaireQuestion] = Field(min_length=5, max_length=5)

    @model_validator(mode="after")
    def question_and_option_ids_must_be_unique(self) -> "QuestionnaireModelOutput":
        question_ids = [question.id for question in self.questions]
        option_ids = [option.id for question in self.questions for option in question.options]
        if len(question_ids) != len(set(question_ids)):
            raise ValueError("question IDs must be unique")
        if len(option_ids) != len(set(option_ids)):
            raise ValueError("option IDs must be globally unique")
        expected_questions = [f"q{index}" for index in range(1, 6)]
        if question_ids != expected_questions:
            raise ValueError("question IDs must be ordered from q1 to q5")
        for question in self.questions:
            expected_options = [f"{question.id}_{suffix}" for suffix in ("a", "b", "c")]
            if [option.id for option in question.options] != expected_options:
                raise ValueError("option IDs must follow the approved qN_a to qN_c pattern")
        return self


class QuestionnaireCriterionSnapshot(StrictModel):
    criterion: CriterionName
    score: int | None = Field(ge=0, le=5)
    explanation: str = Field(min_length=1, max_length=2_000)
    source_ids: list[str] = Field(max_length=50)
    confidence: Decimal | None = Field(default=None, ge=0, le=1)


class QuestionnaireContextSnapshot(StrictModel):
    prioritization_run_id: str
    prioritization_run_version: str
    prioritization_input_hash: str
    rubric_version: str
    weights_version: str
    priority_band_rules_version: str
    problem_id: str
    sector: Sector
    jurisdiction_city: str
    jurisdiction_state: str = Field(min_length=2, max_length=2)
    axis_name: str
    component_identifier: str
    item_identifier: str
    description: str = Field(min_length=1, max_length=8_000)
    maturity_status: str
    rank: int = Field(ge=1)
    priority_score: Decimal = Field(ge=0, le=100)
    priority_band: PriorityBand
    coverage: Decimal = Field(ge=0, le=1)
    confidence: Decimal | None = Field(default=None, ge=0, le=1)
    criteria: list[QuestionnaireCriterionSnapshot] = Field(min_length=4, max_length=4)
    source_id: str
    source_type: str
    source_version: str
    source_region_name: str | None = None
    source_region_type: str | None = None


class QuestionnaireModelInput(StrictModel):
    questionnaire_id: str
    context: QuestionnaireContextSnapshot


class QuestionnaireAnswer(StrictModel):
    question_id: str = Field(min_length=1, max_length=80)
    option_id: str = Field(min_length=1, max_length=80)


class QuestionnaireAnswers(StrictModel):
    answers: list[QuestionnaireAnswer] = Field(min_length=5, max_length=5)

    @model_validator(mode="after")
    def each_question_must_be_answered_once(self) -> "QuestionnaireAnswers":
        question_ids = [answer.question_id for answer in self.answers]
        if len(question_ids) != len(set(question_ids)):
            raise ValueError("each question must be answered exactly once")
        return self


class QuestionnaireRecord(StrictModel):
    id: str
    manager_id: str
    problem_id: str
    prioritization_run_id: str
    context_hash: str
    idempotency_key_hash: str
    context: QuestionnaireContextSnapshot
    status: QuestionnaireStatus
    model: str
    prompt_version: str
    schema_version: str
    questions: list[QuestionnaireQuestion] = Field(default_factory=list, max_length=5)
    ai_run_ids: list[str] = Field(default_factory=list, max_length=2)
    generation_attempts: int = Field(default=0, ge=0, le=2)
    answers: list[QuestionnaireAnswer] = Field(default_factory=list, max_length=5)
    answers_hash: str | None = None
    answer_idempotency_key_hash: str | None = None
    action_plan_id: str | None = None
    error_code: str | None = None
    created_at: datetime
    updated_at: datetime
    answered_at: datetime | None = None


class QuestionnaireReservation(StrictModel):
    questionnaire: QuestionnaireRecord
    created: bool
