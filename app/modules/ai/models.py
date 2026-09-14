"""Persisted, privacy-minimized records for model executions."""

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field

from app.modules.action_plans.models import ActionPlanModelOutput
from app.modules.ai.schemas import DiagnosticModelOutput
from app.modules.benchmarks.models import BenchmarkSimilarityOutput
from app.modules.chat.models import ChatModelOutput
from app.modules.questionnaires.models import QuestionnaireModelOutput
from app.modules.resolutions.models import ResolutionReportOutput


class AiPurpose(StrEnum):
    DIAGNOSTIC_SCORING = "DIAGNOSTIC_SCORING"
    QUESTIONNAIRE_GENERATION = "QUESTIONNAIRE_GENERATION"
    ACTION_PLAN_GENERATION = "ACTION_PLAN_GENERATION"
    CHAT_RESPONSE = "CHAT_RESPONSE"
    REGIONAL_ASSISTANT = "REGIONAL_ASSISTANT"
    RESOLUTION_REPORT = "RESOLUTION_REPORT"
    BENCHMARK_SIMILARITY = "BENCHMARK_SIMILARITY"


class AiRunStatus(StrEnum):
    PENDING = "PENDING"
    RUNNING = "RUNNING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"


class AiRunRecord(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str
    purpose: AiPurpose
    resource_id: str
    model: str
    prompt_version: str
    schema_version: str
    source_ids: list[str]
    input_hash: str
    status: AiRunStatus
    attempts: int = Field(ge=0)
    external_response_id: str | None = None
    output: (
        DiagnosticModelOutput
        | QuestionnaireModelOutput
        | ActionPlanModelOutput
        | ChatModelOutput
        | ResolutionReportOutput
        | BenchmarkSimilarityOutput
        | None
    ) = None
    input_tokens: int | None = Field(default=None, ge=0)
    output_tokens: int | None = Field(default=None, ge=0)
    total_tokens: int | None = Field(default=None, ge=0)
    latency_ms: int | None = Field(default=None, ge=0)
    error_code: str | None = None
    created_at: datetime
    started_at: datetime | None = None
    completed_at: datetime | None = None
