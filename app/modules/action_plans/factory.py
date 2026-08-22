"""Composition root for action-plan generation and progress."""

from pymongo.asynchronous.database import AsyncDatabase

from app.core.config import Settings
from app.db.mongodb import Document
from app.integrations.openai.action_plans import (
    ActionPlanModel,
    DisabledActionPlanModel,
    OpenAiResponsesActionPlanModel,
)
from app.modules.action_plans.repository import MongoActionPlanRepository
from app.modules.action_plans.service import ActionPlanService, ChatSessionCoordinator
from app.modules.ai.prompts import (
    ACTION_PLAN_INSTRUCTIONS,
    ACTION_PLAN_PROMPT_VERSION,
    ACTION_PLAN_REPAIR_INSTRUCTIONS,
    ACTION_PLAN_REPAIR_PROMPT_VERSION,
    ACTION_PLAN_SCHEMA_VERSION,
)
from app.modules.ai.repository import MongoAiRunRepository
from app.modules.questionnaires.repository import MongoQuestionnaireRepository


def build_action_plan_service(
    settings: Settings,
    database: AsyncDatabase[Document],
    chat_session_coordinator: ChatSessionCoordinator | None = None,
) -> ActionPlanService:
    api_key = settings.openai_api_key
    model: ActionPlanModel
    if api_key is None or not api_key.get_secret_value().strip():
        model = DisabledActionPlanModel()
    else:
        model = OpenAiResponsesActionPlanModel(
            api_key=api_key.get_secret_value(),
            base_url=settings.openai_base_url,
            model=settings.openai_action_plan_model,
            reasoning_effort=settings.openai_reasoning_effort,
            timeout_seconds=settings.openai_action_plan_timeout_seconds,
            max_attempts=settings.openai_action_plan_max_attempts,
            max_output_tokens=settings.openai_max_output_tokens,
            circuit_failure_threshold=settings.openai_circuit_failure_threshold,
            circuit_recovery_seconds=settings.openai_circuit_recovery_seconds,
            instructions=ACTION_PLAN_INSTRUCTIONS,
            repair_instructions=ACTION_PLAN_REPAIR_INSTRUCTIONS,
            prompt_version=ACTION_PLAN_PROMPT_VERSION,
            repair_prompt_version=ACTION_PLAN_REPAIR_PROMPT_VERSION,
            schema_version=ACTION_PLAN_SCHEMA_VERSION,
        )
    return ActionPlanService(
        repository=MongoActionPlanRepository(database),
        questionnaire_repository=MongoQuestionnaireRepository(database),
        ai_repository=MongoAiRunRepository(database),
        model=model,
        model_name=settings.openai_action_plan_model,
        job_lease_seconds=settings.action_plan_job_lease_seconds,
        chat_session_coordinator=chat_session_coordinator,
    )
