"""Composition root for the questionnaire workflow."""

from pymongo.asynchronous.database import AsyncDatabase

from app.core.config import Settings
from app.db.mongodb import Document
from app.integrations.openai.questionnaires import (
    DisabledQuestionnaireModel,
    OpenAiResponsesQuestionnaireModel,
    QuestionnaireModel,
)
from app.modules.ai.prompts import (
    QUESTIONNAIRE_INSTRUCTIONS,
    QUESTIONNAIRE_PROMPT_VERSION,
    QUESTIONNAIRE_REPAIR_INSTRUCTIONS,
    QUESTIONNAIRE_REPAIR_PROMPT_VERSION,
    QUESTIONNAIRE_SCHEMA_VERSION,
)
from app.modules.ai.repository import MongoAiRunRepository
from app.modules.problems.service import ProblemService
from app.modules.questionnaires.repository import MongoQuestionnaireRepository
from app.modules.questionnaires.service import ActionPlanCoordinator, QuestionnaireService


def build_questionnaire_service(
    settings: Settings,
    database: AsyncDatabase[Document],
    problem_service: ProblemService,
    action_plan_coordinator: ActionPlanCoordinator | None = None,
) -> QuestionnaireService:
    api_key = settings.openai_api_key
    model: QuestionnaireModel
    if api_key is None or not api_key.get_secret_value().strip():
        model = DisabledQuestionnaireModel()
    else:
        model = OpenAiResponsesQuestionnaireModel(
            api_key=api_key.get_secret_value(),
            base_url=settings.openai_base_url,
            model=settings.openai_questionnaire_model,
            reasoning_effort=settings.openai_reasoning_effort,
            timeout_seconds=settings.openai_timeout_seconds,
            max_attempts=settings.openai_max_attempts,
            max_output_tokens=settings.openai_max_output_tokens,
            circuit_failure_threshold=settings.openai_circuit_failure_threshold,
            circuit_recovery_seconds=settings.openai_circuit_recovery_seconds,
            instructions=QUESTIONNAIRE_INSTRUCTIONS,
            repair_instructions=QUESTIONNAIRE_REPAIR_INSTRUCTIONS,
            prompt_version=QUESTIONNAIRE_PROMPT_VERSION,
            repair_prompt_version=QUESTIONNAIRE_REPAIR_PROMPT_VERSION,
            schema_version=QUESTIONNAIRE_SCHEMA_VERSION,
        )
    return QuestionnaireService(
        repository=MongoQuestionnaireRepository(database),
        ai_repository=MongoAiRunRepository(database),
        problem_service=problem_service,
        model=model,
        model_name=settings.openai_questionnaire_model,
        action_plan_coordinator=action_plan_coordinator,
    )
