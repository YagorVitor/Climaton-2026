"""In-memory identity test doubles with no real personal data."""

from datetime import datetime
from uuid import uuid4

from app.db.mongodb import Document
from app.integrations.brasil_api.cep import CepAddress
from app.modules.auth.models import (
    Jurisdiction,
    NewSessionRecord,
    NewUserRecord,
    Role,
    Sector,
    SessionRecord,
    UserRecord,
)
from app.modules.auth.repository import IdentityAlreadyExistsError


class FakeCepProvider:
    async def lookup(self, cep: str) -> CepAddress:
        locations = {
            "70040900": CepAddress(cep=cep, city="Brasília", state="DF"),
            "01001000": CepAddress(cep=cep, city="São Paulo", state="SP"),
        }
        return locations[cep]


class InMemoryIdentityRepository:
    def __init__(self) -> None:
        self.users: dict[str, UserRecord] = {}
        self.sessions: dict[str, SessionRecord] = {}
        self.audit_events: list[Document] = []
        self.rate_limits: dict[str, tuple[int, datetime]] = {}

    async def ensure_ready(self) -> None:
        return None

    async def create_user(self, user: NewUserRecord) -> UserRecord:
        if any(
            existing.normalized_email == user.normalized_email
            or existing.cpf_lookup_hash == user.cpf_lookup_hash
            for existing in self.users.values()
        ):
            raise IdentityAlreadyExistsError
        identifier = str(uuid4())
        record = UserRecord(
            id=identifier,
            **user.model_dump(mode="python"),
            failed_login_attempts=0,
            locked_until=None,
            active=True,
            updated_at=user.created_at,
        )
        self.users[identifier] = record
        return record

    async def find_user_by_email(self, normalized_email: str) -> UserRecord | None:
        return next(
            (user for user in self.users.values() if user.normalized_email == normalized_email),
            None,
        )

    async def find_user_by_id(self, user_id: str) -> UserRecord | None:
        return self.users.get(user_id)

    async def set_login_failure(
        self, user_id: str, *, attempts: int, locked_until: datetime | None, updated_at: datetime
    ) -> None:
        user = self.users[user_id]
        self.users[user_id] = user.model_copy(
            update={
                "failed_login_attempts": attempts,
                "locked_until": locked_until,
                "updated_at": updated_at,
            }
        )

    async def reset_login_failures(self, user_id: str, *, updated_at: datetime) -> None:
        await self.set_login_failure(user_id, attempts=0, locked_until=None, updated_at=updated_at)

    async def update_profile(
        self, user_id: str, *, changes: Document, updated_at: datetime
    ) -> UserRecord | None:
        current = self.users.get(user_id)
        if current is None:
            return None
        values = current.model_dump(mode="python")
        values.update(changes)
        values["updated_at"] = updated_at
        if "sector" in values:
            values["sector"] = Sector(values["sector"])
        if "role" in values:
            values["role"] = Role(values["role"])
        if "jurisdiction" in values:
            values["jurisdiction"] = Jurisdiction.model_validate(values["jurisdiction"])
        updated = UserRecord.model_validate(values)
        self.users[user_id] = updated
        return updated

    async def create_session(self, session: NewSessionRecord) -> SessionRecord:
        identifier = str(uuid4())
        record = SessionRecord(
            id=identifier,
            **session.model_dump(mode="python"),
            revoked_at=None,
        )
        self.sessions[identifier] = record
        return record

    async def find_session_by_access_hash(self, token_hash: str) -> SessionRecord | None:
        return next(
            (
                session
                for session in self.sessions.values()
                if session.access_token_hash == token_hash
            ),
            None,
        )

    async def find_session_by_refresh_hash(self, token_hash: str) -> SessionRecord | None:
        return next(
            (
                session
                for session in self.sessions.values()
                if session.refresh_token_hash == token_hash
            ),
            None,
        )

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
        current = self.sessions.get(session_id)
        if (
            current is None
            or current.refresh_token_hash != expected_refresh_hash
            or current.revoked_at is not None
        ):
            return False
        self.sessions[session_id] = current.model_copy(
            update={
                "access_token_hash": access_token_hash,
                "refresh_token_hash": refresh_token_hash,
                "access_expires_at": access_expires_at,
                "refresh_expires_at": refresh_expires_at,
                "rotated_at": rotated_at,
            }
        )
        return True

    async def revoke_session(self, session_id: str, *, revoked_at: datetime) -> None:
        current = self.sessions[session_id]
        self.sessions[session_id] = current.model_copy(update={"revoked_at": revoked_at})

    async def add_audit_event(
        self,
        *,
        action: str,
        outcome: str,
        created_at: datetime,
        request_id: str,
        user_id: str | None = None,
    ) -> None:
        self.audit_events.append(
            {
                "action": action,
                "outcome": outcome,
                "created_at": created_at,
                "request_id": request_id,
                "user_id": user_id,
            }
        )

    async def consume_rate_limit(
        self,
        key: str,
        *,
        limit: int,
        window_expires_at: datetime,
        now: datetime,
    ) -> bool:
        count, expires_at = self.rate_limits.get(key, (0, window_expires_at))
        if expires_at <= now:
            count, expires_at = 0, window_expires_at
        if count >= limit:
            return False
        self.rate_limits[key] = (count + 1, expires_at)
        return True

    def set_role(self, user_id: str, role: Role) -> None:
        self.users[user_id] = self.users[user_id].model_copy(update={"role": role})
