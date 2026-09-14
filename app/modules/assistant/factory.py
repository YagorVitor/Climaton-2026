from pymongo.asynchronous.database import AsyncDatabase

from app.core.config import Settings
from app.db.mongodb import Document
from app.integrations.openai.chat import OpenAiResponsesChatModel
from app.modules.ai.repository import MongoAiRunRepository
from app.modules.assistant.service import (
    INSTRUCTIONS,
    PROMPT_VERSION,
    SCHEMA_VERSION,
    RegionalAssistantService,
)
from app.modules.auth.repository import MongoIdentityRepository
from app.modules.problems.repository import MongoProblemRepository


def build_regional_assistant(
    settings: Settings, database: AsyncDatabase[Document]
) -> RegionalAssistantService:
    key = settings.openai_api_key.get_secret_value() if settings.openai_api_key else ""
    return RegionalAssistantService(
        MongoProblemRepository(database),
        MongoAiRunRepository(database),
        OpenAiResponsesChatModel(
            api_key=key,
            base_url=settings.openai_base_url,
            model=settings.openai_chat_model,
            reasoning_effort=settings.openai_chat_reasoning_effort,
            timeout_seconds=settings.openai_chat_timeout_seconds,
            max_attempts=settings.openai_chat_max_attempts,
            max_output_tokens=settings.openai_chat_max_output_tokens,
            circuit_failure_threshold=settings.openai_circuit_failure_threshold,
            circuit_recovery_seconds=settings.openai_circuit_recovery_seconds,
            instructions=INSTRUCTIONS,
            prompt_version=PROMPT_VERSION,
            schema_version=SCHEMA_VERSION,
            purpose="regional_assistant",
        ),
        settings.openai_chat_model,
        MongoIdentityRepository(database),
        enabled=bool(key.strip()),
    )
