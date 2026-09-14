"""MongoDB persistence for idempotent, traceable AI runs."""

import asyncio
from datetime import datetime
from typing import Protocol

from bson import ObjectId
from pymongo import ReturnDocument
from pymongo.asynchronous.database import AsyncDatabase
from pymongo.errors import DuplicateKeyError

from app.db.indexes import ensure_ai_indexes
from app.db.mongodb import Document
from app.integrations.openai.action_plans import ActionPlanModelResult
from app.integrations.openai.benchmarks import BenchmarkSimilarityModelResult
from app.integrations.openai.chat import ChatModelResult
from app.integrations.openai.questionnaires import QuestionnaireModelResult
from app.integrations.openai.reports import ResolutionReportModelResult
from app.integrations.openai.responses import DiagnosticModelResult
from app.modules.action_plans.models import ActionPlanModelOutput
from app.modules.ai.models import AiPurpose, AiRunRecord, AiRunStatus
from app.modules.ai.schemas import DiagnosticModelOutput
from app.modules.benchmarks.models import BenchmarkSimilarityOutput
from app.modules.chat.models import ChatModelOutput
from app.modules.questionnaires.models import QuestionnaireModelOutput
from app.modules.resolutions.models import ResolutionReportOutput


class AiRunRepository(Protocol):
    async def ensure_ready(self) -> None: ...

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
    ) -> AiRunRecord: ...

    async def mark_running(self, run_id: str, *, started_at: datetime) -> AiRunRecord: ...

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
    ) -> AiRunRecord: ...

    async def mark_failed(
        self, run_id: str, *, error_code: str, completed_at: datetime
    ) -> AiRunRecord: ...


def _object_id(value: str) -> ObjectId | None:
    return ObjectId(value) if ObjectId.is_valid(value) else None


def _record(document: Document) -> AiRunRecord:
    purpose = AiPurpose(document["purpose"])
    output: (
        DiagnosticModelOutput
        | QuestionnaireModelOutput
        | ActionPlanModelOutput
        | ChatModelOutput
        | ResolutionReportOutput
        | BenchmarkSimilarityOutput
        | None
    ) = None
    if document.get("output") is not None:
        if purpose is AiPurpose.DIAGNOSTIC_SCORING:
            output = DiagnosticModelOutput.model_validate(document["output"])
        elif purpose is AiPurpose.QUESTIONNAIRE_GENERATION:
            output = QuestionnaireModelOutput.model_validate(document["output"])
        elif purpose is AiPurpose.ACTION_PLAN_GENERATION:
            output = ActionPlanModelOutput.model_validate(document["output"])
        elif purpose in {AiPurpose.CHAT_RESPONSE, AiPurpose.REGIONAL_ASSISTANT}:
            output = ChatModelOutput.model_validate(document["output"])
        elif purpose is AiPurpose.RESOLUTION_REPORT:
            output = ResolutionReportOutput.model_validate(document["output"])
        elif purpose is AiPurpose.BENCHMARK_SIMILARITY:
            output = BenchmarkSimilarityOutput.model_validate(document["output"])
    return AiRunRecord(
        id=str(document["_id"]),
        purpose=purpose,
        resource_id=str(document["resource_id"]),
        model=document["model"],
        prompt_version=document["prompt_version"],
        schema_version=document["schema_version"],
        source_ids=document["source_ids"],
        input_hash=document["input_hash"],
        status=AiRunStatus(document["status"]),
        attempts=document["attempts"],
        external_response_id=document.get("external_response_id"),
        output=output,
        input_tokens=document.get("input_tokens"),
        output_tokens=document.get("output_tokens"),
        total_tokens=document.get("total_tokens"),
        latency_ms=document.get("latency_ms"),
        error_code=document.get("error_code"),
        created_at=document["created_at"],
        started_at=document.get("started_at"),
        completed_at=document.get("completed_at"),
    )


class MongoAiRunRepository:
    def __init__(self, database: AsyncDatabase[Document]) -> None:
        self._database = database
        self._indexes_ready = False
        self._indexes_lock = asyncio.Lock()

    async def ensure_ready(self) -> None:
        if self._indexes_ready:
            return
        async with self._indexes_lock:
            await ensure_ai_indexes(self._database)
            self._indexes_ready = True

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
        identifier = _object_id(resource_id)
        if identifier is None:
            raise ValueError("Invalid AI resource identifier")
        document: Document = {
            "_id": ObjectId(),
            "purpose": purpose.value,
            "resource_id": identifier,
            "model": model,
            "prompt_version": prompt_version,
            "schema_version": schema_version,
            "source_ids": source_ids,
            "input_hash": input_hash,
            "status": AiRunStatus.PENDING.value,
            "attempts": 0,
            "created_at": created_at,
        }
        key = {
            "purpose": purpose.value,
            "resource_id": identifier,
            "input_hash": input_hash,
        }
        try:
            await self._database["ai_runs"].insert_one(document)
        except DuplicateKeyError:
            existing = await self._database["ai_runs"].find_one(key)
            if existing is None:
                raise
            return _record(existing)
        return _record(document)

    async def mark_running(self, run_id: str, *, started_at: datetime) -> AiRunRecord:
        identifier = _object_id(run_id)
        if identifier is None:
            raise ValueError("Invalid AI run identifier")
        document = await self._database["ai_runs"].find_one_and_update(
            {"_id": identifier, "status": {"$in": ["PENDING", "FAILED"]}},
            {
                "$set": {
                    "status": AiRunStatus.RUNNING.value,
                    "started_at": started_at,
                    "completed_at": None,
                    "error_code": None,
                },
                "$inc": {"attempts": 1},
            },
            return_document=ReturnDocument.AFTER,
        )
        if document is None:
            raise RuntimeError("AI run is not claimable")
        return _record(document)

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
        identifier = _object_id(run_id)
        if identifier is None:
            raise ValueError("Invalid AI run identifier")
        document = await self._database["ai_runs"].find_one_and_update(
            {"_id": identifier, "status": AiRunStatus.RUNNING.value},
            {
                "$set": {
                    "status": AiRunStatus.COMPLETED.value,
                    "external_response_id": result.response_id,
                    "output": result.output.model_dump(mode="json"),
                    "input_tokens": result.usage.input_tokens,
                    "output_tokens": result.usage.output_tokens,
                    "total_tokens": result.usage.total_tokens,
                    "latency_ms": result.latency_ms,
                    "completed_at": completed_at,
                }
            },
            return_document=ReturnDocument.AFTER,
        )
        if document is None:
            raise RuntimeError("AI run completion transition failed")
        return _record(document)

    async def mark_failed(
        self, run_id: str, *, error_code: str, completed_at: datetime
    ) -> AiRunRecord:
        identifier = _object_id(run_id)
        if identifier is None:
            raise ValueError("Invalid AI run identifier")
        document = await self._database["ai_runs"].find_one_and_update(
            {"_id": identifier, "status": AiRunStatus.RUNNING.value},
            {
                "$set": {
                    "status": AiRunStatus.FAILED.value,
                    "error_code": error_code,
                    "completed_at": completed_at,
                }
            },
            return_document=ReturnDocument.AFTER,
        )
        if document is None:
            raise RuntimeError("AI run failure transition failed")
        return _record(document)
