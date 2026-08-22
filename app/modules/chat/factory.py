"""Composition root for the temporary scoped chatbot."""

from pymongo.asynchronous.database import AsyncDatabase

from app.core.config import Settings
from app.db.mongodb import Document
from app.integrations.openai.chat import ChatModel, DisabledChatModel, OpenAiResponsesChatModel
from app.modules.action_plans.repository import MongoActionPlanRepository
from app.modules.ai.prompts import CHAT_INSTRUCTIONS, CHAT_PROMPT_VERSION, CHAT_SCHEMA_VERSION
from app.modules.ai.repository import MongoAiRunRepository
from app.modules.chat.repository import MongoChatRepository
from app.modules.chat.service import ChatService
from app.modules.questionnaires.repository import MongoQuestionnaireRepository


def build_chat_service(
    settings: Settings,
    database: AsyncDatabase[Document],
) -> ChatService:
    api_key = settings.openai_api_key
    model: ChatModel
    if api_key is None or not api_key.get_secret_value().strip():
        model = DisabledChatModel()
    else:
        model = OpenAiResponsesChatModel(
            api_key=api_key.get_secret_value(),
            base_url=settings.openai_base_url,
            model=settings.openai_chat_model,
            reasoning_effort=settings.openai_chat_reasoning_effort,
            timeout_seconds=settings.openai_chat_timeout_seconds,
            max_attempts=settings.openai_chat_max_attempts,
            max_output_tokens=settings.openai_chat_max_output_tokens,
            circuit_failure_threshold=settings.openai_circuit_failure_threshold,
            circuit_recovery_seconds=settings.openai_circuit_recovery_seconds,
            instructions=CHAT_INSTRUCTIONS,
            prompt_version=CHAT_PROMPT_VERSION,
            schema_version=CHAT_SCHEMA_VERSION,
        )
    return ChatService(
        repository=MongoChatRepository(database),
        action_plan_repository=MongoActionPlanRepository(database),
        questionnaire_repository=MongoQuestionnaireRepository(database),
        ai_repository=MongoAiRunRepository(database),
        model=model,
        model_name=settings.openai_chat_model,
        max_turns=settings.chat_max_turns,
        history_message_limit=settings.chat_history_message_limit,
    )
