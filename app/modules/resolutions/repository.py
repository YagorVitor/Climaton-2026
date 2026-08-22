"""MongoDB persistence for private completion declarations and report jobs."""

import asyncio
from contextlib import suppress
from datetime import datetime
from typing import Protocol

from bson import ObjectId
from pymongo import ReturnDocument
from pymongo.asynchronous.database import AsyncDatabase
from pymongo.errors import DuplicateKeyError

from app.db.indexes import ensure_resolution_indexes
from app.db.mongodb import Document
from app.modules.action_plans.models import ActionPlanRecord
from app.modules.resolutions.errors import (
    ResolutionIdempotencyConflictError,
    ResolutionNotFoundError,
)
from app.modules.resolutions.models import (
    ResolutionRecord,
    ResolutionReportJobRecord,
    ResolutionReportOutput,
    ResolutionReportStatus,
    ResolutionReservation,
    ResolutionStatement,
)


class ResolutionRepository(Protocol):
    async def ensure_ready(self) -> None: ...

    async def reserve(
        self,
        *,
        plan: ActionPlanRecord,
        chat_session_id: str | None,
        statement: ResolutionStatement,
        input_hash: str,
        idempotency_key_hash: str,
        model: str,
        prompt_version: str,
        schema_version: str,
        report_disclaimer: str,
        created_at: datetime,
    ) -> ResolutionReservation: ...

    async def get(self, resolution_id: str) -> ResolutionRecord | None: ...

    async def get_by_plan(self, action_plan_id: str) -> ResolutionRecord | None: ...

    async def claim_next(
        self,
        *,
        now: datetime,
        lease_until: datetime,
    ) -> ResolutionReportJobRecord | None: ...

    async def mark_report_generated(
        self,
        job_id: str,
        *,
        output: ResolutionReportOutput,
        ai_run_ids: list[str],
        updated_at: datetime,
    ) -> ResolutionRecord: ...

    async def mark_report_failed(
        self,
        job_id: str,
        *,
        error_code: str,
        ai_run_ids: list[str],
        updated_at: datetime,
    ) -> None: ...


def _object_id(value: str) -> ObjectId | None:
    return ObjectId(value) if ObjectId.is_valid(value) else None


def _record(document: Document) -> ResolutionRecord:
    values = dict(document)
    values["id"] = str(values.pop("_id"))
    for field in (
        "action_plan_id",
        "questionnaire_id",
        "problem_id",
        "manager_id",
        "chat_session_id",
        "job_id",
    ):
        if values.get(field) is not None:
            values[field] = str(values[field])
    values["ai_run_ids"] = [str(value) for value in values.get("ai_run_ids", [])]
    return ResolutionRecord.model_validate(values)


def _job_record(document: Document) -> ResolutionReportJobRecord:
    values = dict(document)
    values["id"] = str(values.pop("_id"))
    values["resolution_id"] = str(values["resolution_id"])
    return ResolutionReportJobRecord.model_validate(values)


class MongoResolutionRepository:
    def __init__(self, database: AsyncDatabase[Document]) -> None:
        self._database = database
        self._indexes_ready = False
        self._indexes_lock = asyncio.Lock()

    async def ensure_ready(self) -> None:
        if self._indexes_ready:
            return
        async with self._indexes_lock:
            await ensure_resolution_indexes(self._database)
            self._indexes_ready = True

    async def reserve(
        self,
        *,
        plan: ActionPlanRecord,
        chat_session_id: str | None,
        statement: ResolutionStatement,
        input_hash: str,
        idempotency_key_hash: str,
        model: str,
        prompt_version: str,
        schema_version: str,
        report_disclaimer: str,
        created_at: datetime,
    ) -> ResolutionReservation:
        action_plan = _object_id(plan.id)
        questionnaire = _object_id(plan.questionnaire_id)
        problem = _object_id(plan.problem_id)
        manager = _object_id(plan.manager_id)
        chat_session = _object_id(chat_session_id) if chat_session_id is not None else None
        if any(value is None for value in (action_plan, questionnaire, problem, manager)):
            raise ValueError("Invalid resolution ownership identifier")
        if chat_session_id is not None and chat_session is None:
            raise ValueError("Invalid resolution chat-session identifier")
        resolution_id = ObjectId()
        job_id = ObjectId()
        document: Document = {
            "_id": resolution_id,
            "action_plan_id": action_plan,
            "questionnaire_id": questionnaire,
            "problem_id": problem,
            "manager_id": manager,
            "chat_session_id": chat_session,
            "statement": statement.model_dump(mode="json"),
            "input_hash": input_hash,
            "idempotency_key_hash": idempotency_key_hash,
            "report_status": ResolutionReportStatus.PENDING.value,
            "report": None,
            "model": model,
            "prompt_version": prompt_version,
            "schema_version": schema_version,
            "report_disclaimer": report_disclaimer,
            "publication_status": "PRIVATE",
            "job_id": job_id,
            "ai_run_ids": [],
            "generation_error_code": None,
            "created_at": created_at,
            "updated_at": created_at,
            "reported_at": created_at,
        }
        try:
            await self._database["resolutions"].insert_one(document)
            created = True
        except DuplicateKeyError:
            existing = await self._database["resolutions"].find_one({"action_plan_id": action_plan})
            if existing is None:
                raise
            if (
                existing.get("idempotency_key_hash") != idempotency_key_hash
                or existing.get("input_hash") != input_hash
            ):
                raise ResolutionIdempotencyConflictError from None
            document = existing
            resolution_id = existing["_id"]
            job_id = existing["job_id"]
            created = False
        job: Document = {
            "_id": job_id,
            "resolution_id": resolution_id,
            "input_hash": input_hash,
            "status": ResolutionReportStatus.PENDING.value,
            "attempts": 0,
            "max_attempts": 2,
            "lease_until": None,
            "error_code": None,
            "created_at": created_at,
            "updated_at": created_at,
        }
        with suppress(DuplicateKeyError):
            await self._database["resolution_report_jobs"].insert_one(job)
        return ResolutionReservation(resolution=_record(document), created=created)

    async def get(self, resolution_id: str) -> ResolutionRecord | None:
        identifier = _object_id(resolution_id)
        if identifier is None:
            return None
        document = await self._database["resolutions"].find_one({"_id": identifier})
        return _record(document) if document is not None else None

    async def get_by_plan(self, action_plan_id: str) -> ResolutionRecord | None:
        identifier = _object_id(action_plan_id)
        if identifier is None:
            return None
        document = await self._database["resolutions"].find_one({"action_plan_id": identifier})
        return _record(document) if document is not None else None

    async def claim_next(
        self,
        *,
        now: datetime,
        lease_until: datetime,
    ) -> ResolutionReportJobRecord | None:
        document = await self._database["resolution_report_jobs"].find_one_and_update(
            {
                "$expr": {"$lt": ["$attempts", "$max_attempts"]},
                "$or": [
                    {"status": ResolutionReportStatus.PENDING.value},
                    {
                        "status": ResolutionReportStatus.RUNNING.value,
                        "lease_until": {"$lte": now},
                    },
                ],
            },
            {
                "$set": {
                    "status": ResolutionReportStatus.RUNNING.value,
                    "lease_until": lease_until,
                    "updated_at": now,
                    "error_code": None,
                },
                "$inc": {"attempts": 1},
            },
            sort=[("created_at", 1)],
            return_document=ReturnDocument.AFTER,
        )
        if document is None:
            return None
        await self._database["resolutions"].update_one(
            {"_id": document["resolution_id"]},
            {
                "$set": {
                    "report_status": ResolutionReportStatus.RUNNING.value,
                    "updated_at": now,
                }
            },
        )
        return _job_record(document)

    async def mark_report_generated(
        self,
        job_id: str,
        *,
        output: ResolutionReportOutput,
        ai_run_ids: list[str],
        updated_at: datetime,
    ) -> ResolutionRecord:
        job_identifier = _object_id(job_id)
        run_ids = [_object_id(value) for value in ai_run_ids]
        if job_identifier is None or any(value is None for value in run_ids):
            raise ValueError("Invalid resolution report identifier")
        job = await self._database["resolution_report_jobs"].find_one({"_id": job_identifier})
        if job is None:
            raise ResolutionNotFoundError
        document = await self._database["resolutions"].find_one_and_update(
            {"_id": job["resolution_id"]},
            {
                "$set": {
                    "report_status": ResolutionReportStatus.READY.value,
                    "report": output.model_dump(mode="json"),
                    "ai_run_ids": run_ids,
                    "generation_error_code": None,
                    "updated_at": updated_at,
                }
            },
            return_document=ReturnDocument.AFTER,
        )
        if document is None:
            raise ResolutionNotFoundError
        await self._database["resolution_report_jobs"].update_one(
            {"_id": job_identifier},
            {
                "$set": {
                    "status": ResolutionReportStatus.READY.value,
                    "lease_until": None,
                    "error_code": None,
                    "updated_at": updated_at,
                }
            },
        )
        return _record(document)

    async def mark_report_failed(
        self,
        job_id: str,
        *,
        error_code: str,
        ai_run_ids: list[str],
        updated_at: datetime,
    ) -> None:
        job_identifier = _object_id(job_id)
        run_ids = [_object_id(value) for value in ai_run_ids]
        if job_identifier is None or any(value is None for value in run_ids):
            raise ValueError("Invalid resolution report failure identifier")
        job = await self._database["resolution_report_jobs"].find_one_and_update(
            {"_id": job_identifier},
            {
                "$set": {
                    "status": ResolutionReportStatus.FAILED.value,
                    "lease_until": None,
                    "error_code": error_code,
                    "updated_at": updated_at,
                }
            },
            return_document=ReturnDocument.AFTER,
        )
        if job is not None:
            await self._database["resolutions"].update_one(
                {"_id": job["resolution_id"]},
                {
                    "$set": {
                        "report_status": ResolutionReportStatus.FAILED.value,
                        "ai_run_ids": run_ids,
                        "generation_error_code": error_code,
                        "updated_at": updated_at,
                    }
                },
            )
