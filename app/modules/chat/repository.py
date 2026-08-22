"""MongoDB persistence for bounded chat sessions and separate messages."""

import asyncio
from datetime import datetime
from typing import Protocol

from bson import ObjectId
from pymongo import ReturnDocument
from pymongo.asynchronous.database import AsyncDatabase
from pymongo.errors import DuplicateKeyError

from app.db.indexes import ensure_chat_indexes
from app.db.mongodb import Document
from app.modules.action_plans.models import ActionPlanRecord
from app.modules.chat.errors import (
    ChatClosedError,
    ChatIdempotencyConflictError,
    ChatLimitExceededError,
    ChatResponseUnavailableError,
)
from app.modules.chat.models import (
    ChatCloseReason,
    ChatMessageRecord,
    ChatMessageRole,
    ChatModelOutput,
    ChatSessionRecord,
    ChatSessionStatus,
    ChatTurnReservation,
    ChatTurnStatus,
)


class ChatRepository(Protocol):
    async def ensure_ready(self) -> None: ...

    async def ensure_active(
        self,
        *,
        plan: ActionPlanRecord,
        model: str,
        prompt_version: str,
        schema_version: str,
        scope_policy_version: str,
        max_turns: int,
        created_at: datetime,
    ) -> ChatSessionRecord: ...

    async def get_by_plan(self, action_plan_id: str) -> ChatSessionRecord | None: ...

    async def reserve_turn(
        self,
        *,
        session_id: str,
        manager_id: str,
        content: str,
        input_hash: str,
        idempotency_key_hash: str,
        created_at: datetime,
    ) -> ChatTurnReservation: ...

    async def recent_messages(
        self,
        session_id: str,
        *,
        limit: int,
    ) -> list[ChatMessageRecord]: ...

    async def complete_turn(
        self,
        user_message_id: str,
        *,
        output: ChatModelOutput,
        assistant_content: str,
        ai_run_id: str | None,
        created_at: datetime,
    ) -> ChatMessageRecord: ...

    async def fail_turn(
        self,
        user_message_id: str,
        *,
        error_code: str,
    ) -> None: ...

    async def close_by_plan(
        self,
        action_plan_id: str,
        *,
        reason: ChatCloseReason,
        closed_at: datetime,
    ) -> ChatSessionRecord | None: ...


def _object_id(value: str) -> ObjectId | None:
    return ObjectId(value) if ObjectId.is_valid(value) else None


def _session_record(document: Document) -> ChatSessionRecord:
    values = dict(document)
    values["id"] = str(values.pop("_id"))
    for field in ("action_plan_id", "questionnaire_id", "problem_id", "manager_id"):
        values[field] = str(values[field])
    return ChatSessionRecord.model_validate(values)


def _message_record(document: Document) -> ChatMessageRecord:
    values = dict(document)
    values["id"] = str(values.pop("_id"))
    for field in ("session_id", "turn_id", "ai_run_id"):
        if values.get(field) is not None:
            values[field] = str(values[field])
    return ChatMessageRecord.model_validate(values)


class MongoChatRepository:
    def __init__(self, database: AsyncDatabase[Document]) -> None:
        self._database = database
        self._indexes_ready = False
        self._indexes_lock = asyncio.Lock()

    async def ensure_ready(self) -> None:
        if self._indexes_ready:
            return
        async with self._indexes_lock:
            await ensure_chat_indexes(self._database)
            self._indexes_ready = True

    async def ensure_active(
        self,
        *,
        plan: ActionPlanRecord,
        model: str,
        prompt_version: str,
        schema_version: str,
        scope_policy_version: str,
        max_turns: int,
        created_at: datetime,
    ) -> ChatSessionRecord:
        action_plan = _object_id(plan.id)
        questionnaire = _object_id(plan.questionnaire_id)
        problem = _object_id(plan.problem_id)
        manager = _object_id(plan.manager_id)
        if any(value is None for value in (action_plan, questionnaire, problem, manager)):
            raise ValueError("Invalid chat ownership identifier")
        document: Document = {
            "_id": ObjectId(),
            "action_plan_id": action_plan,
            "questionnaire_id": questionnaire,
            "problem_id": problem,
            "manager_id": manager,
            "status": ChatSessionStatus.ACTIVE.value,
            "close_reason": None,
            "model": model,
            "prompt_version": prompt_version,
            "schema_version": schema_version,
            "scope_policy_version": scope_policy_version,
            "max_turns": max_turns,
            "turn_count": 0,
            "created_at": created_at,
            "updated_at": created_at,
            "last_message_at": None,
            "closed_at": None,
        }
        try:
            await self._database["chat_sessions"].insert_one(document)
        except DuplicateKeyError:
            existing = await self._database["chat_sessions"].find_one(
                {"action_plan_id": action_plan}
            )
            if existing is None:
                raise
            return _session_record(existing)
        return _session_record(document)

    async def get_by_plan(self, action_plan_id: str) -> ChatSessionRecord | None:
        identifier = _object_id(action_plan_id)
        if identifier is None:
            return None
        document = await self._database["chat_sessions"].find_one({"action_plan_id": identifier})
        return _session_record(document) if document is not None else None

    async def reserve_turn(
        self,
        *,
        session_id: str,
        manager_id: str,
        content: str,
        input_hash: str,
        idempotency_key_hash: str,
        created_at: datetime,
    ) -> ChatTurnReservation:
        session = _object_id(session_id)
        manager = _object_id(manager_id)
        if session is None or manager is None:
            raise ChatClosedError
        existing = await self._database["chat_messages"].find_one(
            {"session_id": session, "idempotency_key_hash": idempotency_key_hash}
        )
        if existing is not None:
            return await self._existing_reservation(existing, input_hash=input_hash)
        session_document = await self._database["chat_sessions"].find_one_and_update(
            {
                "_id": session,
                "manager_id": manager,
                "status": ChatSessionStatus.ACTIVE.value,
                "$expr": {"$lt": ["$turn_count", "$max_turns"]},
            },
            {
                "$inc": {"turn_count": 1},
                "$set": {"updated_at": created_at, "last_message_at": created_at},
            },
            return_document=ReturnDocument.AFTER,
        )
        if session_document is None:
            current = await self._database["chat_sessions"].find_one(
                {"_id": session, "manager_id": manager}
            )
            if current is None or current["status"] != ChatSessionStatus.ACTIVE.value:
                raise ChatClosedError
            raise ChatLimitExceededError
        turn_id = ObjectId()
        user_document: Document = {
            "_id": ObjectId(),
            "session_id": session,
            "turn_id": turn_id,
            "role": ChatMessageRole.USER.value,
            "content": content,
            "turn_status": ChatTurnStatus.PENDING.value,
            "scope_status": None,
            "source_ids": [],
            "ai_run_id": None,
            "idempotency_key_hash": idempotency_key_hash,
            "input_hash": input_hash,
            "error_code": None,
            "created_at": created_at,
        }
        try:
            await self._database["chat_messages"].insert_one(user_document)
        except DuplicateKeyError:
            await self._database["chat_sessions"].update_one(
                {"_id": session, "turn_count": {"$gt": 0}},
                {"$inc": {"turn_count": -1}},
            )
            concurrent = await self._database["chat_messages"].find_one(
                {"session_id": session, "idempotency_key_hash": idempotency_key_hash}
            )
            if concurrent is None:
                raise
            return await self._existing_reservation(concurrent, input_hash=input_hash)
        return ChatTurnReservation(
            session=_session_record(session_document),
            user_message=_message_record(user_document),
            created=True,
        )

    async def _existing_reservation(
        self,
        user_document: Document,
        *,
        input_hash: str,
    ) -> ChatTurnReservation:
        if user_document.get("input_hash") != input_hash:
            raise ChatIdempotencyConflictError
        session = await self._database["chat_sessions"].find_one(
            {"_id": user_document["session_id"]}
        )
        if session is None:
            raise ChatClosedError
        assistant = await self._database["chat_messages"].find_one(
            {
                "session_id": user_document["session_id"],
                "turn_id": user_document["turn_id"],
                "role": ChatMessageRole.ASSISTANT.value,
            }
        )
        return ChatTurnReservation(
            session=_session_record(session),
            user_message=_message_record(user_document),
            assistant_message=_message_record(assistant) if assistant is not None else None,
            created=False,
        )

    async def recent_messages(
        self,
        session_id: str,
        *,
        limit: int,
    ) -> list[ChatMessageRecord]:
        identifier = _object_id(session_id)
        if identifier is None:
            return []
        cursor = (
            self._database["chat_messages"]
            .find(
                {
                    "session_id": identifier,
                    "turn_status": ChatTurnStatus.COMPLETED.value,
                }
            )
            .sort("created_at", -1)
            .limit(limit)
        )
        messages = [_message_record(document) async for document in cursor]
        messages.reverse()
        return messages

    async def complete_turn(
        self,
        user_message_id: str,
        *,
        output: ChatModelOutput,
        assistant_content: str,
        ai_run_id: str | None,
        created_at: datetime,
    ) -> ChatMessageRecord:
        user_identifier = _object_id(user_message_id)
        ai_run = _object_id(ai_run_id) if ai_run_id is not None else None
        if user_identifier is None or (ai_run_id is not None and ai_run is None):
            raise ValueError("Invalid chat completion identifier")
        user = await self._database["chat_messages"].find_one({"_id": user_identifier})
        if user is None or user["turn_status"] != ChatTurnStatus.PENDING.value:
            raise ChatResponseUnavailableError
        assistant: Document = {
            "_id": ObjectId(),
            "session_id": user["session_id"],
            "turn_id": user["turn_id"],
            "role": ChatMessageRole.ASSISTANT.value,
            "content": assistant_content,
            "turn_status": ChatTurnStatus.COMPLETED.value,
            "scope_status": output.scope_status.value,
            "source_ids": output.source_ids,
            "ai_run_id": ai_run,
            "idempotency_key_hash": None,
            "input_hash": None,
            "error_code": None,
            "created_at": created_at,
        }
        try:
            await self._database["chat_messages"].insert_one(assistant)
        except DuplicateKeyError:
            existing = await self._database["chat_messages"].find_one(
                {
                    "session_id": user["session_id"],
                    "turn_id": user["turn_id"],
                    "role": ChatMessageRole.ASSISTANT.value,
                }
            )
            if existing is None:
                raise
            return _message_record(existing)
        await self._database["chat_messages"].update_one(
            {"_id": user_identifier, "turn_status": ChatTurnStatus.PENDING.value},
            {
                "$set": {
                    "turn_status": ChatTurnStatus.COMPLETED.value,
                    "scope_status": output.scope_status.value,
                    "ai_run_id": ai_run,
                    "error_code": None,
                }
            },
        )
        return _message_record(assistant)

    async def fail_turn(
        self,
        user_message_id: str,
        *,
        error_code: str,
    ) -> None:
        identifier = _object_id(user_message_id)
        if identifier is None:
            return
        await self._database["chat_messages"].update_one(
            {"_id": identifier, "turn_status": ChatTurnStatus.PENDING.value},
            {
                "$set": {
                    "turn_status": ChatTurnStatus.FAILED.value,
                    "error_code": error_code,
                }
            },
        )

    async def close_by_plan(
        self,
        action_plan_id: str,
        *,
        reason: ChatCloseReason,
        closed_at: datetime,
    ) -> ChatSessionRecord | None:
        identifier = _object_id(action_plan_id)
        if identifier is None:
            return None
        document = await self._database["chat_sessions"].find_one_and_update(
            {"action_plan_id": identifier, "status": ChatSessionStatus.ACTIVE.value},
            {
                "$set": {
                    "status": ChatSessionStatus.CLOSED.value,
                    "close_reason": reason.value,
                    "closed_at": closed_at,
                    "updated_at": closed_at,
                }
            },
            return_document=ReturnDocument.AFTER,
        )
        if document is None:
            existing = await self._database["chat_sessions"].find_one(
                {"action_plan_id": identifier}
            )
            return _session_record(existing) if existing is not None else None
        return _session_record(document)
