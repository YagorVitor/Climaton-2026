"""In-memory AI ports used by deterministic tests."""

from datetime import datetime
from uuid import uuid4

from app.integrations.openai.action_plans import ActionPlanModelResult
from app.integrations.openai.benchmarks import BenchmarkSimilarityModelResult
from app.integrations.openai.chat import ChatModelResult
from app.integrations.openai.questionnaires import QuestionnaireModelResult
from app.integrations.openai.reports import ResolutionReportModelResult
from app.integrations.openai.responses import DiagnosticModelResult
from app.modules.ai.models import AiPurpose, AiRunRecord, AiRunStatus


class InMemoryAiRunRepository:
    def __init__(self) -> None:
        self.runs: dict[str, AiRunRecord] = {}

    async def ensure_ready(self) -> None:
        return None

    async def create_or_get(
        self,
        *,
        purpose: AiPurpose,
        resource_id: str,
        model: str,
        prompt_version: str,
        schema_version: str,
        source_ids: list[str],
        input_hash: str,
        created_at: datetime,
    ) -> AiRunRecord:
        for run in self.runs.values():
            if (
                run.purpose is purpose
                and run.resource_id == resource_id
                and run.input_hash == input_hash
            ):
                return run
        run = AiRunRecord(
            id=str(uuid4()),
            purpose=purpose,
            resource_id=resource_id,
            model=model,
            prompt_version=prompt_version,
            schema_version=schema_version,
            source_ids=source_ids,
            input_hash=input_hash,
            status=AiRunStatus.PENDING,
            attempts=0,
            created_at=created_at,
        )
        self.runs[run.id] = run
        return run

    async def mark_running(self, run_id: str, *, started_at: datetime) -> AiRunRecord:
        run = self.runs[run_id].model_copy(
            update={
                "status": AiRunStatus.RUNNING,
                "attempts": self.runs[run_id].attempts + 1,
                "started_at": started_at,
                "completed_at": None,
                "error_code": None,
            }
        )
        self.runs[run_id] = run
        return run

    async def mark_completed(
        self,
        run_id: str,
        *,
        result: (
            DiagnosticModelResult
            | QuestionnaireModelResult
            | ActionPlanModelResult
            | ChatModelResult
            | ResolutionReportModelResult
            | BenchmarkSimilarityModelResult
        ),
        completed_at: datetime,
    ) -> AiRunRecord:
        run = self.runs[run_id].model_copy(
            update={
                "status": AiRunStatus.COMPLETED,
                "external_response_id": result.response_id,
                "output": result.output,
                "input_tokens": result.usage.input_tokens,
                "output_tokens": result.usage.output_tokens,
                "total_tokens": result.usage.total_tokens,
                "latency_ms": result.latency_ms,
                "completed_at": completed_at,
            }
        )
        self.runs[run_id] = run
        return run

    async def mark_failed(
        self, run_id: str, *, error_code: str, completed_at: datetime
    ) -> AiRunRecord:
        run = self.runs[run_id].model_copy(
            update={
                "status": AiRunStatus.FAILED,
                "error_code": error_code,
                "completed_at": completed_at,
            }
        )
        self.runs[run_id] = run
        return run
