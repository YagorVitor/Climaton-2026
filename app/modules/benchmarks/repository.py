"""MongoDB persistence for reviewed benchmark cases."""

import asyncio
from datetime import datetime
from typing import Protocol

from bson import ObjectId
from pymongo import ReturnDocument
from pymongo.asynchronous.database import AsyncDatabase
from pymongo.errors import DuplicateKeyError

from app.db.indexes import ensure_benchmark_indexes
from app.db.mongodb import Document
from app.modules.benchmarks.errors import BenchmarkConflictError, BenchmarkNotFoundError
from app.modules.benchmarks.models import BenchmarkCaseRecord, BenchmarkStatus


class BenchmarkRepository(Protocol):
    async def ensure_ready(self) -> None: ...
    async def create(self, case: BenchmarkCaseRecord) -> BenchmarkCaseRecord: ...
    async def get(self, case_id: str) -> BenchmarkCaseRecord | None: ...
    async def get_by_resolution(self, resolution_id: str) -> BenchmarkCaseRecord | None: ...
    async def review(
        self,
        case_id: str,
        *,
        approved: bool,
        reviewer_id: str,
        comment: str | None,
        reviewed_at: datetime,
        public_summary: str | None = None,
    ) -> BenchmarkCaseRecord: ...
    async def list_for_review(
        self, *, status: BenchmarkStatus, limit: int, offset: int
    ) -> list[BenchmarkCaseRecord]: ...
    async def list_candidates(
        self, *, limit: int, exclude_manager_id: str | None = None
    ) -> list[BenchmarkCaseRecord]: ...
    async def list_approved(self, *, limit: int) -> list[BenchmarkCaseRecord]: ...


def _object_id(value: str) -> ObjectId | None:
    return ObjectId(value) if ObjectId.is_valid(value) else None


def _record(document: Document) -> BenchmarkCaseRecord:
    values = dict(document)
    values["id"] = str(values.pop("_id"))
    for field in ("resolution_id", "problem_id", "manager_id", "reviewed_by"):
        if values.get(field) is not None:
            values[field] = str(values[field])
    return BenchmarkCaseRecord.model_validate(values)


class MongoBenchmarkRepository:
    def __init__(self, database: AsyncDatabase[Document]) -> None:
        self._database = database
        self._ready = False
        self._lock = asyncio.Lock()

    async def ensure_ready(self) -> None:
        if self._ready:
            return
        async with self._lock:
            await ensure_benchmark_indexes(self._database)
            self._ready = True

    async def create(self, case: BenchmarkCaseRecord) -> BenchmarkCaseRecord:
        document = case.model_dump(mode="python", exclude={"id"})
        document["_id"] = ObjectId()
        for field in ("resolution_id", "problem_id", "manager_id"):
            identifier = _object_id(str(document[field]))
            if identifier is None:
                raise ValueError("Invalid benchmark identifier")
            document[field] = identifier
        try:
            await self._database["benchmark_cases"].insert_one(document)
        except DuplicateKeyError:
            raise BenchmarkConflictError from None
        return _record(document)

    async def get(self, case_id: str) -> BenchmarkCaseRecord | None:
        identifier = _object_id(case_id)
        if identifier is None:
            return None
        document = await self._database["benchmark_cases"].find_one({"_id": identifier})
        return _record(document) if document else None

    async def get_by_resolution(self, resolution_id: str) -> BenchmarkCaseRecord | None:
        identifier = _object_id(resolution_id)
        if identifier is None:
            return None
        document = await self._database["benchmark_cases"].find_one({"resolution_id": identifier})
        return _record(document) if document else None

    async def review(
        self,
        case_id: str,
        *,
        approved: bool,
        reviewer_id: str,
        comment: str | None,
        reviewed_at: datetime,
        public_summary: str | None = None,
    ) -> BenchmarkCaseRecord:
        identifier = _object_id(case_id)
        reviewer = _object_id(reviewer_id)
        if identifier is None or reviewer is None:
            raise BenchmarkNotFoundError
        document = await self._database["benchmark_cases"].find_one_and_update(
            {"_id": identifier, "status": BenchmarkStatus.PENDING_REVIEW.value},
            {
                "$set": {
                    "status": (
                        BenchmarkStatus.APPROVED if approved else BenchmarkStatus.REJECTED
                    ).value,
                    **({"public_summary": public_summary} if public_summary is not None else {}),
                    "review_comment": comment,
                    "reviewed_by": reviewer,
                    "reviewed_at": reviewed_at,
                    "updated_at": reviewed_at,
                }
            },
            return_document=ReturnDocument.AFTER,
        )
        if document is None:
            raise BenchmarkNotFoundError
        return _record(document)

    async def list_for_review(
        self, *, status: BenchmarkStatus, limit: int, offset: int
    ) -> list[BenchmarkCaseRecord]:
        cursor = (
            self._database["benchmark_cases"]
            .find({"status": status.value})
            .sort([("created_at", 1), ("_id", 1)])
            .skip(offset)
            .limit(limit)
        )
        return [_record(document) async for document in cursor]

    async def list_candidates(
        self, *, limit: int, exclude_manager_id: str | None = None
    ) -> list[BenchmarkCaseRecord]:
        query: Document = {
            "status": BenchmarkStatus.APPROVED.value,
            "publication_authorized": True,
            "contact_authorized": True,
        }
        if exclude_manager_id is not None:
            identifier = _object_id(exclude_manager_id)
            if identifier is None:
                raise ValueError("Invalid manager identifier")
            query["manager_id"] = {"$ne": identifier}
        cursor = self._database["benchmark_cases"].find(query).sort("reviewed_at", -1).limit(limit)
        return [_record(document) async for document in cursor]

    async def list_approved(self, *, limit: int) -> list[BenchmarkCaseRecord]:
        cursor = (
            self._database["benchmark_cases"]
            .find({"status": BenchmarkStatus.APPROVED.value, "publication_authorized": True})
            .sort("reviewed_at", -1)
            .limit(limit)
        )
        return [_record(document) async for document in cursor]
