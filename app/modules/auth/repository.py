"""Identity persistence port and PyMongo Async implementation."""

import asyncio
from datetime import datetime
from typing import Protocol

from bson import ObjectId
from pymongo import ReturnDocument
from pymongo.asynchronous.database import AsyncDatabase
from pymongo.errors import DuplicateKeyError

from app.db.indexes import ensure_identity_indexes
from app.db.mongodb import Document
from app.modules.auth.models import (
    Jurisdiction,
    NewSessionRecord,
    NewUserRecord,
    Role,
    Sector,
    SessionRecord,
    UserRecord,
)


class IdentityAlreadyExistsError(Exception):
    """A unique identity attribute already exists."""


class IdentityRepository(Protocol):
    async def ensure_ready(self) -> None: ...

    async def create_user(self, user: NewUserRecord) -> UserRecord: ...

    async def find_user_by_email(self, normalized_email: str) -> UserRecord | None: ...

    async def find_user_by_id(self, user_id: str) -> UserRecord | None: ...

    async def set_login_failure(
        self, user_id: str, *, attempts: int, locked_until: datetime | None, updated_at: datetime
    ) -> None: ...

    async def reset_login_failures(self, user_id: str, *, updated_at: datetime) -> None: ...

    async def update_profile(
        self, user_id: str, *, changes: Document, updated_at: datetime
    ) -> UserRecord | None: ...

    async def create_session(self, session: NewSessionRecord) -> SessionRecord: ...

    async def find_session_by_access_hash(self, token_hash: str) -> SessionRecord | None: ...

    async def find_session_by_refresh_hash(self, token_hash: str) -> SessionRecord | None: ...

    async def rotate_session(
        self,
        session_id: str,
        *,
        expected_refresh_hash: str,
        access_token_hash: str,
        refresh_token_hash: str,
        access_expires_at: datetime,
        refresh_expires_at: datetime,
        rotated_at: datetime,
    ) -> bool: ...

    async def revoke_session(self, session_id: str, *, revoked_at: datetime) -> None: ...

    async def add_audit_event(
        self,
        *,
        action: str,
        outcome: str,
        created_at: datetime,
        request_id: str,
        user_id: str | None = None,
    ) -> None: ...

    async def consume_rate_limit(
        self,
        key: str,
        *,
        limit: int,
        window_expires_at: datetime,
        now: datetime,
    ) -> bool: ...


def _object_id(value: str) -> ObjectId | None:
    return ObjectId(value) if ObjectId.is_valid(value) else None


def _user_from_document(document: Document) -> UserRecord:
    return UserRecord(
        id=str(document["_id"]),
        full_name=document["full_name"],
        email=document["email"],
        normalized_email=document["normalized_email"],
        phone=document["phone"],
        password_hash=document["password_hash"],
        cpf_lookup_hash=document["cpf_lookup_hash"],
        sector=Sector(document["sector"]),
        sector_catalog_version=document["sector_catalog_version"],
        jurisdiction=Jurisdiction.model_validate(document["jurisdiction"]),
        jurisdiction_confirmed=document["jurisdiction_confirmed"],
        role=Role(document["role"]),
        email_verified=document["email_verified"],
        cpf_verification_status=document["cpf_verification_status"],
        public_service_link_status=document["public_service_link_status"],
        failed_login_attempts=document["failed_login_attempts"],
        locked_until=document.get("locked_until"),
        active=document["active"],
        created_at=document["created_at"],
        updated_at=document["updated_at"],
    )


def _session_from_document(document: Document) -> SessionRecord:
    return SessionRecord(
        id=str(document["_id"]),
        user_id=str(document["user_id"]),
        access_token_hash=document["access_token_hash"],
        refresh_token_hash=document["refresh_token_hash"],
        access_expires_at=document["access_expires_at"],
        refresh_expires_at=document["refresh_expires_at"],
        revoked_at=document.get("revoked_at"),
        created_at=document["created_at"],
        rotated_at=document.get("rotated_at"),
    )


class MongoIdentityRepository:
    def __init__(self, database: AsyncDatabase[Document]) -> None:
        self._database = database
        self._indexes_ready = False
        self._indexes_lock = asyncio.Lock()

    async def ensure_ready(self) -> None:
        if self._indexes_ready:
            return
        async with self._indexes_lock:
            await ensure_identity_indexes(self._database)
            self._indexes_ready = True

    async def create_user(self, user: NewUserRecord) -> UserRecord:
        user_id = ObjectId()
        document: Document = {
            "_id": user_id,
            **user.model_dump(mode="python"),
            "sector": user.sector.value,
            "role": user.role.value,
            "jurisdiction": user.jurisdiction.model_dump(mode="python"),
            "failed_login_attempts": 0,
            "locked_until": None,
            "active": True,
            "updated_at": user.created_at,
        }
        try:
            await self._database["users"].insert_one(document)
        except DuplicateKeyError as exc:
            raise IdentityAlreadyExistsError from exc
        return _user_from_document(document)

    async def find_user_by_email(self, normalized_email: str) -> UserRecord | None:
        document = await self._database["users"].find_one({"normalized_email": normalized_email})
        return _user_from_document(document) if document is not None else None

    async def find_user_by_id(self, user_id: str) -> UserRecord | None:
        object_id = _object_id(user_id)
        if object_id is None:
            return None
        document = await self._database["users"].find_one({"_id": object_id})
        return _user_from_document(document) if document is not None else None

    async def set_login_failure(
        self, user_id: str, *, attempts: int, locked_until: datetime | None, updated_at: datetime
    ) -> None:
        object_id = _object_id(user_id)
        if object_id is None:
            return
        await self._database["users"].update_one(
            {"_id": object_id},
            {
                "$set": {
                    "failed_login_attempts": attempts,
                    "locked_until": locked_until,
                    "updated_at": updated_at,
                }
            },
        )

    async def reset_login_failures(self, user_id: str, *, updated_at: datetime) -> None:
        await self.set_login_failure(user_id, attempts=0, locked_until=None, updated_at=updated_at)

    async def update_profile(
        self, user_id: str, *, changes: Document, updated_at: datetime
    ) -> UserRecord | None:
        object_id = _object_id(user_id)
        if object_id is None:
            return None
        document = await self._database["users"].find_one_and_update(
            {"_id": object_id, "active": True},
            {"$set": {**changes, "updated_at": updated_at}},
            return_document=ReturnDocument.AFTER,
        )
        return _user_from_document(document) if document is not None else None

    async def create_session(self, session: NewSessionRecord) -> SessionRecord:
        user_id = _object_id(session.user_id)
        if user_id is None:
            raise ValueError("Session user ID is invalid")
        document: Document = {
            "_id": ObjectId(),
            **session.model_dump(mode="python"),
            "user_id": user_id,
            "revoked_at": None,
            "rotated_at": None,
        }
        await self._database["sessions"].insert_one(document)
        return _session_from_document(document)

    async def find_session_by_access_hash(self, token_hash: str) -> SessionRecord | None:
        document = await self._database["sessions"].find_one({"access_token_hash": token_hash})
        return _session_from_document(document) if document is not None else None

    async def find_session_by_refresh_hash(self, token_hash: str) -> SessionRecord | None:
        document = await self._database["sessions"].find_one({"refresh_token_hash": token_hash})
        return _session_from_document(document) if document is not None else None

    async def rotate_session(
        self,
        session_id: str,
        *,
        expected_refresh_hash: str,
        access_token_hash: str,
        refresh_token_hash: str,
        access_expires_at: datetime,
        refresh_expires_at: datetime,
        rotated_at: datetime,
    ) -> bool:
        object_id = _object_id(session_id)
        if object_id is None:
            return False
        result = await self._database["sessions"].update_one(
            {
                "_id": object_id,
                "refresh_token_hash": expected_refresh_hash,
                "revoked_at": None,
            },
            {
                "$set": {
                    "access_token_hash": access_token_hash,
                    "refresh_token_hash": refresh_token_hash,
                    "access_expires_at": access_expires_at,
                    "refresh_expires_at": refresh_expires_at,
                    "rotated_at": rotated_at,
                }
            },
        )
        return result.modified_count == 1

    async def revoke_session(self, session_id: str, *, revoked_at: datetime) -> None:
        object_id = _object_id(session_id)
        if object_id is None:
            return
        await self._database["sessions"].update_one(
            {"_id": object_id, "revoked_at": None}, {"$set": {"revoked_at": revoked_at}}
        )

    async def add_audit_event(
        self,
        *,
        action: str,
        outcome: str,
        created_at: datetime,
        request_id: str,
        user_id: str | None = None,
    ) -> None:
        document: Document = {
            "action": action,
            "outcome": outcome,
            "created_at": created_at,
            "request_id": request_id,
        }
        if user_id is not None:
            object_id = _object_id(user_id)
            if object_id is not None:
                document["user_id"] = object_id
        await self._database["audit_events"].insert_one(document)

    async def consume_rate_limit(
        self,
        key: str,
        *,
        limit: int,
        window_expires_at: datetime,
        now: datetime,
    ) -> bool:
        collection = self._database["auth_rate_limits"]
        for _attempt in range(3):
            current = await collection.find_one({"_id": key})
            if current is None:
                try:
                    await collection.insert_one(
                        {
                            "_id": key,
                            "count": 1,
                            "window_started_at": now,
                            "expires_at": window_expires_at,
                        }
                    )
                    return True
                except DuplicateKeyError:
                    continue

            if current["expires_at"] <= now:
                result = await collection.update_one(
                    {"_id": key, "expires_at": current["expires_at"]},
                    {
                        "$set": {
                            "count": 1,
                            "window_started_at": now,
                            "expires_at": window_expires_at,
                        }
                    },
                )
                if result.modified_count == 1:
                    return True
                continue

            if current["count"] >= limit:
                return False
            result = await collection.update_one(
                {"_id": key, "count": current["count"]}, {"$inc": {"count": 1}}
            )
            if result.modified_count == 1:
                return True
        return False
