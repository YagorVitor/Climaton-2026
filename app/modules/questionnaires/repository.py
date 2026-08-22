"""MongoDB persistence for immutable questionnaire context and bounded answers."""

import asyncio
from datetime import datetime
from typing import Protocol

from bson import ObjectId
from pymongo import ReturnDocument
from pymongo.asynchronous.database import AsyncDatabase
from pymongo.errors import DuplicateKeyError

from app.db.indexes import ensure_questionnaire_indexes
from app.db.mongodb import Document
from app.modules.questionnaires.errors import (
    QuestionnaireIdempotencyConflictError,
    QuestionnaireInvalidStateError,
)
from app.modules.questionnaires.models import (
    QuestionnaireAnswer,
    QuestionnaireContextSnapshot,
    QuestionnaireModelOutput,
    QuestionnaireRecord,
    QuestionnaireReservation,
    QuestionnaireStatus,
)


class QuestionnaireRepository(Protocol):
    async def ensure_ready(self) -> None: ...

    async def reserve(
        self,
        *,
        manager_id: str,
        problem_id: str,
        prioritization_run_id: str,
        context_hash: str,
        idempotency_key_hash: str,
        context: QuestionnaireContextSnapshot,
        model: str,
        prompt_version: str,
        schema_version: str,
        created_at: datetime,
    ) -> QuestionnaireReservation: ...

    async def mark_ready(
        self,
        questionnaire_id: str,
        *,
        output: QuestionnaireModelOutput,
        ai_run_ids: list[str],
        updated_at: datetime,
    ) -> QuestionnaireRecord: ...

    async def mark_failed(
        self,
        questionnaire_id: str,
        *,
        ai_run_ids: list[str],
        error_code: str,
        updated_at: datetime,
    ) -> QuestionnaireRecord: ...

    async def get(self, questionnaire_id: str) -> QuestionnaireRecord | None: ...

    async def submit_answers(
        self,
        questionnaire_id: str,
        *,
        answers: list[QuestionnaireAnswer],
        answers_hash: str,
        idempotency_key_hash: str,
        answered_at: datetime,
    ) -> QuestionnaireRecord: ...

    async def link_action_plan(
        self,
        questionnaire_id: str,
        *,
        action_plan_id: str,
        updated_at: datetime,
    ) -> QuestionnaireRecord: ...


def _object_id(value: str) -> ObjectId | None:
    return ObjectId(value) if ObjectId.is_valid(value) else None


def _record(document: Document) -> QuestionnaireRecord:
    values = dict(document)
    values["id"] = str(values.pop("_id"))
    for field in ("manager_id", "problem_id", "prioritization_run_id"):
        values[field] = str(values[field])
    values["ai_run_ids"] = [str(value) for value in values.get("ai_run_ids", [])]
    if values.get("action_plan_id") is not None:
        values["action_plan_id"] = str(values["action_plan_id"])
    return QuestionnaireRecord.model_validate(values)


class MongoQuestionnaireRepository:
    def __init__(self, database: AsyncDatabase[Document]) -> None:
        self._database = database
        self._indexes_ready = False
        self._indexes_lock = asyncio.Lock()

    async def ensure_ready(self) -> None:
        if self._indexes_ready:
            return
        async with self._indexes_lock:
            await ensure_questionnaire_indexes(self._database)
            self._indexes_ready = True

    async def reserve(
        self,
        *,
        manager_id: str,
        problem_id: str,
        prioritization_run_id: str,
        context_hash: str,
        idempotency_key_hash: str,
        context: QuestionnaireContextSnapshot,
        model: str,
        prompt_version: str,
        schema_version: str,
        created_at: datetime,
    ) -> QuestionnaireReservation:
        manager = _object_id(manager_id)
        problem = _object_id(problem_id)
        run = _object_id(prioritization_run_id)
        if manager is None or problem is None or run is None:
            raise ValueError("Invalid questionnaire ownership identifier")
        key_filter = {
            "manager_id": manager,
            "idempotency_key_hash": idempotency_key_hash,
        }
        existing = await self._database["questionnaires"].find_one(key_filter)
        if existing is not None:
            if existing["context_hash"] != context_hash:
                raise QuestionnaireIdempotencyConflictError
            return QuestionnaireReservation(questionnaire=_record(existing), created=False)
        context_filter = {
            "manager_id": manager,
            "problem_id": problem,
            "prioritization_run_id": run,
            "context_hash": context_hash,
        }
        existing = await self._database["questionnaires"].find_one(context_filter)
        if existing is not None:
            if existing["idempotency_key_hash"] != idempotency_key_hash:
                raise QuestionnaireIdempotencyConflictError
            return QuestionnaireReservation(questionnaire=_record(existing), created=False)
        document: Document = {
            "_id": ObjectId(),
            **context_filter,
            "idempotency_key_hash": idempotency_key_hash,
            "context": context.model_dump(mode="json"),
            "status": QuestionnaireStatus.GENERATING.value,
            "model": model,
            "prompt_version": prompt_version,
            "schema_version": schema_version,
            "questions": [],
            "ai_run_ids": [],
            "generation_attempts": 0,
            "answers": [],
            "answers_hash": None,
            "answer_idempotency_key_hash": None,
            "action_plan_id": None,
            "error_code": None,
            "created_at": created_at,
            "updated_at": created_at,
            "answered_at": None,
        }
        try:
            await self._database["questionnaires"].insert_one(document)
        except DuplicateKeyError:
            concurrent = await self._database["questionnaires"].find_one(
                {"$or": [key_filter, context_filter]}
            )
            if concurrent is None:
                raise
            if (
                concurrent["context_hash"] != context_hash
                or concurrent["idempotency_key_hash"] != idempotency_key_hash
            ):
                raise QuestionnaireIdempotencyConflictError from None
            return QuestionnaireReservation(questionnaire=_record(concurrent), created=False)
        return QuestionnaireReservation(questionnaire=_record(document), created=True)

    async def mark_ready(
        self,
        questionnaire_id: str,
        *,
        output: QuestionnaireModelOutput,
        ai_run_ids: list[str],
        updated_at: datetime,
    ) -> QuestionnaireRecord:
        identifier = _object_id(questionnaire_id)
        run_identifiers = [_object_id(value) for value in ai_run_ids]
        if identifier is None or any(value is None for value in run_identifiers):
            raise ValueError("Invalid questionnaire generation identifier")
        document = await self._database["questionnaires"].find_one_and_update(
            {"_id": identifier, "status": QuestionnaireStatus.GENERATING.value},
            {
                "$set": {
                    "status": QuestionnaireStatus.READY.value,
                    "questions": [item.model_dump(mode="json") for item in output.questions],
                    "ai_run_ids": run_identifiers,
                    "generation_attempts": len(ai_run_ids),
                    "error_code": None,
                    "updated_at": updated_at,
                }
            },
            return_document=ReturnDocument.AFTER,
        )
        if document is None:
            raise QuestionnaireInvalidStateError
        return _record(document)

    async def link_action_plan(
        self,
        questionnaire_id: str,
        *,
        action_plan_id: str,
        updated_at: datetime,
    ) -> QuestionnaireRecord:
        identifier = _object_id(questionnaire_id)
        action_plan = _object_id(action_plan_id)
        if identifier is None or action_plan is None:
            raise QuestionnaireInvalidStateError
        document = await self._database["questionnaires"].find_one_and_update(
            {"_id": identifier, "action_plan_id": {"$in": [None, action_plan]}},
            {"$set": {"action_plan_id": action_plan, "updated_at": updated_at}},
            return_document=ReturnDocument.AFTER,
        )
        if document is None:
            raise QuestionnaireInvalidStateError
        return _record(document)

    async def mark_failed(
        self,
        questionnaire_id: str,
        *,
        ai_run_ids: list[str],
        error_code: str,
        updated_at: datetime,
    ) -> QuestionnaireRecord:
        identifier = _object_id(questionnaire_id)
        run_identifiers = [_object_id(value) for value in ai_run_ids]
        if identifier is None or any(value is None for value in run_identifiers):
            raise ValueError("Invalid questionnaire generation identifier")
        document = await self._database["questionnaires"].find_one_and_update(
            {"_id": identifier, "status": QuestionnaireStatus.GENERATING.value},
            {
                "$set": {
                    "status": QuestionnaireStatus.FAILED.value,
                    "ai_run_ids": run_identifiers,
                    "generation_attempts": len(ai_run_ids),
                    "error_code": error_code,
                    "updated_at": updated_at,
                }
            },
            return_document=ReturnDocument.AFTER,
        )
        if document is None:
            existing = await self._database["questionnaires"].find_one({"_id": identifier})
            if existing is None:
                raise QuestionnaireInvalidStateError
            return _record(existing)
        return _record(document)

    async def get(self, questionnaire_id: str) -> QuestionnaireRecord | None:
        identifier = _object_id(questionnaire_id)
        if identifier is None:
            return None
        document = await self._database["questionnaires"].find_one({"_id": identifier})
        return _record(document) if document is not None else None

    async def submit_answers(
        self,
        questionnaire_id: str,
        *,
        answers: list[QuestionnaireAnswer],
        answers_hash: str,
        idempotency_key_hash: str,
        answered_at: datetime,
    ) -> QuestionnaireRecord:
        identifier = _object_id(questionnaire_id)
        if identifier is None:
            raise QuestionnaireInvalidStateError
        existing = await self._database["questionnaires"].find_one({"_id": identifier})
        if existing is None:
            raise QuestionnaireInvalidStateError
        if existing["status"] == QuestionnaireStatus.ANSWERED.value:
            if (
                existing.get("answers_hash") != answers_hash
                or existing.get("answer_idempotency_key_hash") != idempotency_key_hash
            ):
                raise QuestionnaireIdempotencyConflictError
            return _record(existing)
        document = await self._database["questionnaires"].find_one_and_update(
            {"_id": identifier, "status": QuestionnaireStatus.READY.value},
            {
                "$set": {
                    "status": QuestionnaireStatus.ANSWERED.value,
                    "answers": [answer.model_dump(mode="json") for answer in answers],
                    "answers_hash": answers_hash,
                    "answer_idempotency_key_hash": idempotency_key_hash,
                    "answered_at": answered_at,
                    "updated_at": answered_at,
                }
            },
            return_document=ReturnDocument.AFTER,
        )
        if document is None:
            raise QuestionnaireInvalidStateError
        return _record(document)
