"""Composition root for private resolution reporting."""

from pymongo.asynchronous.database import AsyncDatabase

from app.core.config import Settings
from app.db.mongodb import Document
from app.integrations.openai.reports import (
    DisabledResolutionReportModel,
    OpenAiResponsesResolutionReportModel,
    ResolutionReportModel,
)
from app.modules.action_plans.repository import MongoActionPlanRepository
from app.modules.action_plans.service import ActionPlanService, ChatSessionCoordinator
from app.modules.ai.prompts import (
    RESOLUTION_REPORT_INSTRUCTIONS,
    RESOLUTION_REPORT_PROMPT_VERSION,
    RESOLUTION_REPORT_REPAIR_INSTRUCTIONS,
    RESOLUTION_REPORT_REPAIR_PROMPT_VERSION,
    RESOLUTION_REPORT_SCHEMA_VERSION,
)
from app.modules.ai.repository import MongoAiRunRepository
from app.modules.chat.repository import MongoChatRepository
from app.modules.questionnaires.repository import MongoQuestionnaireRepository
from app.modules.resolutions.repository import MongoResolutionRepository
from app.modules.resolutions.service import ResolutionService


def build_resolution_service(
    settings: Settings,
    database: AsyncDatabase[Document],
    action_plan_service: ActionPlanService,
    chat_session_coordinator: ChatSessionCoordinator | None = None,
) -> ResolutionService:
    api_key = settings.openai_api_key
    model: ResolutionReportModel
    if api_key is None or not api_key.get_secret_value().strip():
        model = DisabledResolutionReportModel()
    else:
        model = OpenAiResponsesResolutionReportModel(
            api_key=api_key.get_secret_value(),
            base_url=settings.openai_base_url,
            model=settings.openai_resolution_report_model,
            reasoning_effort=settings.openai_resolution_report_reasoning_effort,
            timeout_seconds=settings.openai_resolution_report_timeout_seconds,
            max_attempts=settings.openai_resolution_report_max_attempts,
            max_output_tokens=settings.openai_resolution_report_max_output_tokens,
            circuit_failure_threshold=settings.openai_circuit_failure_threshold,
            circuit_recovery_seconds=settings.openai_circuit_recovery_seconds,
            instructions=RESOLUTION_REPORT_INSTRUCTIONS,
            repair_instructions=RESOLUTION_REPORT_REPAIR_INSTRUCTIONS,
            prompt_version=RESOLUTION_REPORT_PROMPT_VERSION,
            repair_prompt_version=RESOLUTION_REPORT_REPAIR_PROMPT_VERSION,
            schema_version=RESOLUTION_REPORT_SCHEMA_VERSION,
        )
    return ResolutionService(
        repository=MongoResolutionRepository(database),
        action_plan_repository=MongoActionPlanRepository(database),
        action_plan_service=action_plan_service,
        questionnaire_repository=MongoQuestionnaireRepository(database),
        chat_repository=MongoChatRepository(database),
        ai_repository=MongoAiRunRepository(database),
        model=model,
        model_name=settings.openai_resolution_report_model,
        job_lease_seconds=settings.resolution_report_job_lease_seconds,
        chat_transcript_message_limit=settings.chat_max_turns * 2,
        chat_session_coordinator=chat_session_coordinator,
    )
