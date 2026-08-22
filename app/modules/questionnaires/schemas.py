"""HTTP schemas for questionnaire generation and answer submission."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict

from app.modules.questionnaires.models import (
    QuestionnaireAnswer,
    QuestionnaireAnswers,
    QuestionnaireQuestion,
    QuestionnaireRecord,
    QuestionnaireStatus,
)


class SubmitQuestionnaireAnswersRequest(QuestionnaireAnswers):
    pass


class QuestionnaireResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str
    problem_id: str
    prioritization_run_id: str
    status: QuestionnaireStatus
    questions: list[QuestionnaireQuestion]
    answers: list[QuestionnaireAnswer]
    model: str
    prompt_version: str
    schema_version: str
    created_at: datetime
    answered_at: datetime | None
    action_plan_id: str | None

    @classmethod
    def from_record(cls, record: QuestionnaireRecord) -> "QuestionnaireResponse":
        return cls(
            id=record.id,
            problem_id=record.problem_id,
            prioritization_run_id=record.prioritization_run_id,
            status=record.status,
            questions=record.questions,
            answers=record.answers,
            model=record.model,
            prompt_version=record.prompt_version,
            schema_version=record.schema_version,
            created_at=record.created_at,
            answered_at=record.answered_at,
            action_plan_id=record.action_plan_id,
        )
