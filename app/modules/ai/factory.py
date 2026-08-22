"""Composition root for diagnostic AI orchestration."""

from pymongo.asynchronous.database import AsyncDatabase

from app.core.config import Settings
from app.db.mongodb import Document
from app.integrations.openai.responses import (
    DiagnosticModel,
    DisabledDiagnosticModel,
    OpenAiResponsesDiagnosticModel,
)
from app.modules.ai.prompts import (
    DIAGNOSTIC_INSTRUCTIONS,
    DIAGNOSTIC_PROMPT_VERSION,
    DIAGNOSTIC_SCHEMA_VERSION,
)
from app.modules.ai.repository import MongoAiRunRepository
from app.modules.ai.service import DiagnosticAiService
from app.modules.problems.repository import MongoProblemRepository
from app.modules.problems.service import ProblemService


def build_diagnostic_ai_service(
    settings: Settings,
    database: AsyncDatabase[Document],
    problem_service: ProblemService,
) -> DiagnosticAiService:
    problem_repository = MongoProblemRepository(database)
    api_key = settings.openai_api_key
    model: DiagnosticModel
    if api_key is None or not api_key.get_secret_value().strip():
        model = DisabledDiagnosticModel()
    else:
        model = OpenAiResponsesDiagnosticModel(
            api_key=api_key.get_secret_value(),
            base_url=settings.openai_base_url,
            model=settings.openai_diagnostic_model,
            reasoning_effort=settings.openai_reasoning_effort,
            timeout_seconds=settings.openai_timeout_seconds,
            max_attempts=settings.openai_max_attempts,
            max_output_tokens=settings.openai_max_output_tokens,
            circuit_failure_threshold=settings.openai_circuit_failure_threshold,
            circuit_recovery_seconds=settings.openai_circuit_recovery_seconds,
            instructions=DIAGNOSTIC_INSTRUCTIONS,
            prompt_version=DIAGNOSTIC_PROMPT_VERSION,
            schema_version=DIAGNOSTIC_SCHEMA_VERSION,
        )
    return DiagnosticAiService(
        ai_repository=MongoAiRunRepository(database),
        problem_repository=problem_repository,
        problem_service=problem_service,
        model=model,
        model_name=settings.openai_diagnostic_model,
        max_run_attempts=settings.openai_run_max_attempts,
    )
