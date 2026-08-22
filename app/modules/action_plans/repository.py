"""MongoDB persistence for action-plan states, progress, and recoverable jobs."""

import asyncio
from datetime import datetime
from typing import Protocol

from bson import ObjectId
from pymongo import ReturnDocument
from pymongo.asynchronous.database import AsyncDatabase
from pymongo.errors import DuplicateKeyError

from app.db.indexes import ensure_action_plan_indexes
from app.db.mongodb import Document
from app.modules.action_plans.errors import (
    ActionPlanInvalidStateError,
    ActionPlanNotFoundError,
    ActionPlanStepNotFoundError,
)
from app.modules.action_plans.models import (
    ActionPlanJobRecord,
    ActionPlanJobStatus,
    ActionPlanModelOutput,
    ActionPlanRecord,
    ActionPlanState,
    ActionPlanStepRecord,
    ActionPlanTransition,
)


class ActionPlanRepository(Protocol):
    async def ensure_ready(self) -> None: ...

    async def ensure_pending(
        self,
        *,
        questionnaire_id: str,
        problem_id: str,
        manager_id: str,
        model: str,
        prompt_version: str,
        schema_version: str,
        disclaimer_version: str,
        disclaimer: str,
        created_at: datetime,
    ) -> ActionPlanRecord: ...

    async def get(self, action_plan_id: str) -> ActionPlanRecord | None: ...

    async def enqueue(
        self,
        action_plan_id: str,
        *,
        input_hash: str,
        updated_at: datetime,
    ) -> ActionPlanRecord: ...

    async def claim_next(
        self,
        *,
        now: datetime,
        lease_until: datetime,
    ) -> ActionPlanJobRecord | None: ...

    async def mark_generated(
        self,
        job_id: str,
        *,
        output: ActionPlanModelOutput,
        ai_run_ids: list[str],
        updated_at: datetime,
    ) -> ActionPlanRecord: ...

    async def mark_generation_failed(
        self,
        job_id: str,
        *,
        error_code: str,
        ai_run_ids: list[str],
        updated_at: datetime,
    ) -> None: ...

    async def decide(
        self,
        action_plan_id: str,
        *,
        manager_id: str,
        accept: bool,
        comment: str | None,
        updated_at: datetime,
    ) -> ActionPlanRecord: ...

    async def complete_step(
        self,
        action_plan_id: str,
        *,
        manager_id: str,
        step_id: str,
        updated_at: datetime,
    ) -> ActionPlanRecord: ...

    async def mark_completion_reported(
        self,
        action_plan_id: str,
        *,
        manager_id: str,
        resolution_id: str,
        updated_at: datetime,
    ) -> ActionPlanRecord: ...


def _object_id(value: str) -> ObjectId | None:
    return ObjectId(value) if ObjectId.is_valid(value) else None


def _plan_record(document: Document) -> ActionPlanRecord:
    values = dict(document)
    values["id"] = str(values.pop("_id"))
    for field in (
        "questionnaire_id",
        "problem_id",
        "manager_id",
        "job_id",
        "resolution_id",
    ):
        if values.get(field) is not None:
            values[field] = str(values[field])
    values["ai_run_ids"] = [str(value) for value in values.get("ai_run_ids", [])]
    return ActionPlanRecord.model_validate(values)


def _job_record(document: Document) -> ActionPlanJobRecord:
    values = dict(document)
    values["id"] = str(values.pop("_id"))
    values["action_plan_id"] = str(values["action_plan_id"])
    return ActionPlanJobRecord.model_validate(values)


class MongoActionPlanRepository:
    def __init__(self, database: AsyncDatabase[Document]) -> None:
        self._database = database
        self._indexes_ready = False
        self._indexes_lock = asyncio.Lock()

    async def ensure_ready(self) -> None:
        if self._indexes_ready:
            return
        async with self._indexes_lock:
            await ensure_action_plan_indexes(self._database)
            self._indexes_ready = True

    async def ensure_pending(
        self,
        *,
        questionnaire_id: str,
        problem_id: str,
        manager_id: str,
        model: str,
        prompt_version: str,
        schema_version: str,
        disclaimer_version: str,
        disclaimer: str,
        created_at: datetime,
    ) -> ActionPlanRecord:
        questionnaire = _object_id(questionnaire_id)
        problem = _object_id(problem_id)
        manager = _object_id(manager_id)
        if questionnaire is None or problem is None or manager is None:
            raise ValueError("Invalid action-plan ownership identifier")
        transition_draft = ActionPlanTransition(
            from_state=None,
            to_state=ActionPlanState.DRAFT,
            actor_type="system",
            created_at=created_at,
        )
        transition_pending = ActionPlanTransition(
            from_state=ActionPlanState.DRAFT,
            to_state=ActionPlanState.QUESTIONNAIRE_PENDING,
            actor_type="system",
            created_at=created_at,
        )
        document: Document = {
            "_id": ObjectId(),
            "questionnaire_id": questionnaire,
            "problem_id": problem,
            "manager_id": manager,
            "state": ActionPlanState.QUESTIONNAIRE_PENDING.value,
            "model": model,
            "prompt_version": prompt_version,
            "schema_version": schema_version,
            "disclaimer_version": disclaimer_version,
            "disclaimer": disclaimer,
            "input_hash": None,
            "objective": None,
            "rationale": None,
            "assumptions": [],
            "source_ids": [],
            "steps": [],
            "completed_steps": 0,
            "total_steps": 0,
            "job_id": None,
            "job_status": None,
            "ai_run_ids": [],
            "generation_error_code": None,
            "review_comment": None,
            "resolution_id": None,
            "transitions": [
                transition_draft.model_dump(mode="json"),
                transition_pending.model_dump(mode="json"),
            ],
            "created_at": created_at,
            "updated_at": created_at,
        }
        try:
            await self._database["action_plans"].insert_one(document)
        except DuplicateKeyError:
            existing = await self._database["action_plans"].find_one(
                {"questionnaire_id": questionnaire}
            )
            if existing is None:
                raise
            return _plan_record(existing)
        return _plan_record(document)

    async def get(self, action_plan_id: str) -> ActionPlanRecord | None:
        identifier = _object_id(action_plan_id)
        if identifier is None:
            return None
        document = await self._database["action_plans"].find_one({"_id": identifier})
        return _plan_record(document) if document is not None else None

    async def enqueue(
        self,
        action_plan_id: str,
        *,
        input_hash: str,
        updated_at: datetime,
    ) -> ActionPlanRecord:
        identifier = _object_id(action_plan_id)
        if identifier is None:
            raise ActionPlanInvalidStateError
        current = await self._database["action_plans"].find_one({"_id": identifier})
        if current is None:
            raise ActionPlanNotFoundError
        if current["state"] != ActionPlanState.QUESTIONNAIRE_PENDING.value:
            if current.get("input_hash") == input_hash and current["state"] in {
                ActionPlanState.GENERATING.value,
                ActionPlanState.READY.value,
                ActionPlanState.PLAN_REVIEW.value,
                ActionPlanState.REJECTED.value,
                ActionPlanState.ACCEPTED.value,
                ActionPlanState.IN_PROGRESS.value,
                ActionPlanState.AWAITING_EVIDENCE.value,
            }:
                return _plan_record(current)
            raise ActionPlanInvalidStateError
        job: Document = {
            "_id": ObjectId(),
            "action_plan_id": identifier,
            "input_hash": input_hash,
            "status": ActionPlanJobStatus.PENDING.value,
            "attempts": 0,
            "max_attempts": 2,
            "lease_until": None,
            "error_code": None,
            "created_at": updated_at,
            "updated_at": updated_at,
        }
        try:
            await self._database["action_plan_jobs"].insert_one(job)
        except DuplicateKeyError:
            existing_job = await self._database["action_plan_jobs"].find_one(
                {"action_plan_id": identifier, "input_hash": input_hash}
            )
            if existing_job is None:
                raise
            job = existing_job
        transition = ActionPlanTransition(
            from_state=ActionPlanState.QUESTIONNAIRE_PENDING,
            to_state=ActionPlanState.GENERATING,
            actor_type="system",
            created_at=updated_at,
        )
        document = await self._database["action_plans"].find_one_and_update(
            {"_id": identifier, "state": ActionPlanState.QUESTIONNAIRE_PENDING.value},
            {
                "$set": {
                    "state": ActionPlanState.GENERATING.value,
                    "input_hash": input_hash,
                    "job_id": job["_id"],
                    "job_status": job["status"],
                    "updated_at": updated_at,
                },
                "$push": {"transitions": transition.model_dump(mode="json")},
            },
            return_document=ReturnDocument.AFTER,
        )
        if document is None:
            concurrent = await self._database["action_plans"].find_one({"_id": identifier})
            if concurrent is None or concurrent.get("input_hash") != input_hash:
                raise ActionPlanInvalidStateError
            document = concurrent
        return _plan_record(document)

    async def claim_next(
        self,
        *,
        now: datetime,
        lease_until: datetime,
    ) -> ActionPlanJobRecord | None:
        document = await self._database["action_plan_jobs"].find_one_and_update(
            {
                "$expr": {"$lt": ["$attempts", "$max_attempts"]},
                "$or": [
                    {"status": ActionPlanJobStatus.PENDING.value},
                    {
                        "status": ActionPlanJobStatus.RUNNING.value,
                        "lease_until": {"$lte": now},
                    },
                ],
            },
            {
                "$set": {
                    "status": ActionPlanJobStatus.RUNNING.value,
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
        await self._database["action_plans"].update_one(
            {"_id": document["action_plan_id"]},
            {"$set": {"job_status": ActionPlanJobStatus.RUNNING.value, "updated_at": now}},
        )
        return _job_record(document)

    async def mark_generated(
        self,
        job_id: str,
        *,
        output: ActionPlanModelOutput,
        ai_run_ids: list[str],
        updated_at: datetime,
    ) -> ActionPlanRecord:
        job_identifier = _object_id(job_id)
        run_ids = [_object_id(value) for value in ai_run_ids]
        if job_identifier is None or any(value is None for value in run_ids):
            raise ValueError("Invalid action-plan generation identifier")
        job = await self._database["action_plan_jobs"].find_one({"_id": job_identifier})
        if job is None:
            raise ActionPlanInvalidStateError
        ready = ActionPlanTransition(
            from_state=ActionPlanState.GENERATING,
            to_state=ActionPlanState.READY,
            actor_type="system",
            created_at=updated_at,
        )
        review = ActionPlanTransition(
            from_state=ActionPlanState.READY,
            to_state=ActionPlanState.PLAN_REVIEW,
            actor_type="system",
            created_at=updated_at,
        )
        steps = [
            ActionPlanStepRecord(**step.model_dump(), completed=False).model_dump(mode="json")
            for step in output.steps
        ]
        document = await self._database["action_plans"].find_one_and_update(
            {
                "_id": job["action_plan_id"],
                "state": ActionPlanState.GENERATING.value,
                "job_id": job_identifier,
            },
            {
                "$set": {
                    "state": ActionPlanState.PLAN_REVIEW.value,
                    "objective": output.objective,
                    "rationale": output.rationale,
                    "assumptions": output.assumptions,
                    "source_ids": output.source_ids,
                    "steps": steps,
                    "completed_steps": 0,
                    "total_steps": len(steps),
                    "job_status": ActionPlanJobStatus.COMPLETED.value,
                    "ai_run_ids": run_ids,
                    "generation_error_code": None,
                    "updated_at": updated_at,
                },
                "$push": {
                    "transitions": {
                        "$each": [ready.model_dump(mode="json"), review.model_dump(mode="json")]
                    }
                },
            },
            return_document=ReturnDocument.AFTER,
        )
        if document is None:
            existing = await self._database["action_plans"].find_one(
                {"_id": job["action_plan_id"], "job_id": job_identifier}
            )
            if existing is None or existing["state"] not in {
                ActionPlanState.PLAN_REVIEW.value,
                ActionPlanState.REJECTED.value,
                ActionPlanState.IN_PROGRESS.value,
                ActionPlanState.AWAITING_EVIDENCE.value,
            }:
                raise ActionPlanInvalidStateError
            document = existing
        await self._database["action_plan_jobs"].update_one(
            {"_id": job_identifier, "status": ActionPlanJobStatus.RUNNING.value},
            {
                "$set": {
                    "status": ActionPlanJobStatus.COMPLETED.value,
                    "lease_until": None,
                    "updated_at": updated_at,
                }
            },
        )
        return _plan_record(document)

    async def mark_generation_failed(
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
            raise ValueError("Invalid action-plan failure identifier")
        job = await self._database["action_plan_jobs"].find_one_and_update(
            {"_id": job_identifier, "status": ActionPlanJobStatus.RUNNING.value},
            {
                "$set": {
                    "status": ActionPlanJobStatus.FAILED.value,
                    "lease_until": None,
                    "error_code": error_code,
                    "updated_at": updated_at,
                }
            },
            return_document=ReturnDocument.AFTER,
        )
        if job is not None:
            await self._database["action_plans"].update_one(
                {"_id": job["action_plan_id"], "state": ActionPlanState.GENERATING.value},
                {
                    "$set": {
                        "job_status": ActionPlanJobStatus.FAILED.value,
                        "ai_run_ids": run_ids,
                        "generation_error_code": error_code,
                        "updated_at": updated_at,
                    }
                },
            )

    async def decide(
        self,
        action_plan_id: str,
        *,
        manager_id: str,
        accept: bool,
        comment: str | None,
        updated_at: datetime,
    ) -> ActionPlanRecord:
        identifier = _object_id(action_plan_id)
        manager = _object_id(manager_id)
        if identifier is None or manager is None:
            raise ActionPlanNotFoundError
        next_state = ActionPlanState.IN_PROGRESS if accept else ActionPlanState.REJECTED
        transitions = [
            ActionPlanTransition(
                from_state=ActionPlanState.PLAN_REVIEW,
                to_state=ActionPlanState.ACCEPTED if accept else ActionPlanState.REJECTED,
                actor_type="manager",
                actor_id=manager_id,
                reason=comment,
                created_at=updated_at,
            )
        ]
        if accept:
            transitions.append(
                ActionPlanTransition(
                    from_state=ActionPlanState.ACCEPTED,
                    to_state=ActionPlanState.IN_PROGRESS,
                    actor_type="system",
                    created_at=updated_at,
                )
            )
        document = await self._database["action_plans"].find_one_and_update(
            {
                "_id": identifier,
                "manager_id": manager,
                "state": ActionPlanState.PLAN_REVIEW.value,
            },
            {
                "$set": {
                    "state": next_state.value,
                    "review_comment": comment,
                    "updated_at": updated_at,
                },
                "$push": {
                    "transitions": {"$each": [item.model_dump(mode="json") for item in transitions]}
                },
            },
            return_document=ReturnDocument.AFTER,
        )
        if document is None:
            existing = await self._database["action_plans"].find_one(
                {"_id": identifier, "manager_id": manager}
            )
            if existing is None:
                raise ActionPlanNotFoundError
            raise ActionPlanInvalidStateError
        return _plan_record(document)

    async def complete_step(
        self,
        action_plan_id: str,
        *,
        manager_id: str,
        step_id: str,
        updated_at: datetime,
    ) -> ActionPlanRecord:
        identifier = _object_id(action_plan_id)
        manager = _object_id(manager_id)
        if identifier is None or manager is None:
            raise ActionPlanNotFoundError
        current = await self._database["action_plans"].find_one(
            {"_id": identifier, "manager_id": manager}
        )
        if current is None:
            raise ActionPlanNotFoundError
        if current["state"] != ActionPlanState.IN_PROGRESS.value:
            raise ActionPlanInvalidStateError
        matching = [step for step in current["steps"] if step["id"] == step_id]
        if not matching:
            raise ActionPlanStepNotFoundError
        if matching[0].get("completed"):
            return _plan_record(current)
        completed_steps = int(current["completed_steps"]) + 1
        total_steps = int(current["total_steps"])
        final = completed_steps == total_steps
        update: Document = {
            "$set": {
                "steps.$[step].completed": True,
                "steps.$[step].completed_at": updated_at,
                "completed_steps": completed_steps,
                "updated_at": updated_at,
            }
        }
        if final:
            transition = ActionPlanTransition(
                from_state=ActionPlanState.IN_PROGRESS,
                to_state=ActionPlanState.AWAITING_EVIDENCE,
                actor_type="system",
                created_at=updated_at,
            )
            update["$set"]["state"] = ActionPlanState.AWAITING_EVIDENCE.value
            update["$push"] = {"transitions": transition.model_dump(mode="json")}
        document = await self._database["action_plans"].find_one_and_update(
            {
                "_id": identifier,
                "manager_id": manager,
                "state": ActionPlanState.IN_PROGRESS.value,
                "steps": {"$elemMatch": {"id": step_id, "completed": False}},
            },
            update,
            array_filters=[{"step.id": step_id, "step.completed": False}],
            return_document=ReturnDocument.AFTER,
        )
        if document is None:
            concurrent = await self._database["action_plans"].find_one(
                {"_id": identifier, "manager_id": manager}
            )
            if concurrent is not None and any(
                step["id"] == step_id and step.get("completed") for step in concurrent["steps"]
            ):
                return _plan_record(concurrent)
            raise ActionPlanInvalidStateError
        return _plan_record(document)

    async def mark_completion_reported(
        self,
        action_plan_id: str,
        *,
        manager_id: str,
        resolution_id: str,
        updated_at: datetime,
    ) -> ActionPlanRecord:
        identifier = _object_id(action_plan_id)
        manager = _object_id(manager_id)
        resolution = _object_id(resolution_id)
        if identifier is None or manager is None or resolution is None:
            raise ActionPlanNotFoundError
        transition = ActionPlanTransition(
            from_state=ActionPlanState.AWAITING_EVIDENCE,
            to_state=ActionPlanState.COMPLETED_REPORTED,
            actor_type="manager",
            actor_id=manager_id,
            reason="Resolution completion was self-reported.",
            created_at=updated_at,
        )
        document = await self._database["action_plans"].find_one_and_update(
            {
                "_id": identifier,
                "manager_id": manager,
                "state": ActionPlanState.AWAITING_EVIDENCE.value,
                "completed_steps": {"$gt": 0},
                "$expr": {"$eq": ["$completed_steps", "$total_steps"]},
            },
            {
                "$set": {
                    "state": ActionPlanState.COMPLETED_REPORTED.value,
                    "resolution_id": resolution,
                    "updated_at": updated_at,
                },
                "$push": {"transitions": transition.model_dump(mode="json")},
            },
            return_document=ReturnDocument.AFTER,
        )
        if document is None:
            existing = await self._database["action_plans"].find_one(
                {"_id": identifier, "manager_id": manager}
            )
            if (
                existing is not None
                and existing.get("state") == ActionPlanState.COMPLETED_REPORTED.value
                and existing.get("resolution_id") == resolution
            ):
                return _plan_record(existing)
            if existing is None:
                raise ActionPlanNotFoundError
            raise ActionPlanInvalidStateError
        return _plan_record(document)
