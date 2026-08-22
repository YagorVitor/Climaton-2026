"""Registration, authentication, token rotation, RBAC identity, and profile service."""

from collections.abc import Callable
from datetime import UTC, datetime, timedelta

from app.core.security import OpaqueTokenManager, PasswordManager, lookup_digest, normalize_email
from app.db.mongodb import Document
from app.integrations.brasil_api.cep import (
    CepNotFoundError,
    CepProvider,
    CepProviderUnavailableError,
)
from app.modules.auth.errors import (
    AuthRateLimitedError,
    CepNotFoundApplicationError,
    CepUnavailableApplicationError,
    InvalidCredentialsError,
    InvalidSessionError,
    RegistrationUnavailableError,
    UserNotFoundError,
)
from app.modules.auth.models import (
    SECTOR_CATALOG_VERSION,
    Jurisdiction,
    NewSessionRecord,
    NewUserRecord,
    SessionRecord,
    UserRecord,
)
from app.modules.auth.repository import IdentityAlreadyExistsError, IdentityRepository
from app.modules.auth.schemas import (
    LoginRequest,
    LoginResponse,
    ProfileUpdateRequest,
    RegisterRequest,
    RegistrationResponse,
    TokenResponse,
    UserResponse,
)


class IdentityService:
    def __init__(
        self,
        *,
        repository: IdentityRepository,
        cep_provider: CepProvider,
        password_manager: PasswordManager,
        token_manager: OpaqueTokenManager,
        cpf_hmac_key: str,
        access_token_ttl_seconds: int,
        refresh_token_ttl_seconds: int,
        max_failed_attempts: int,
        lockout_seconds: int,
        rate_limit_attempts: int,
        rate_limit_window_seconds: int,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self._repository = repository
        self._cep_provider = cep_provider
        self._passwords = password_manager
        self._tokens = token_manager
        self._cpf_hmac_key = cpf_hmac_key
        self._access_ttl = timedelta(seconds=access_token_ttl_seconds)
        self._refresh_ttl = timedelta(seconds=refresh_token_ttl_seconds)
        self._max_failed_attempts = max_failed_attempts
        self._lockout = timedelta(seconds=lockout_seconds)
        self._rate_limit_attempts = rate_limit_attempts
        self._rate_limit_window = timedelta(seconds=rate_limit_window_seconds)
        self._clock = clock or (lambda: datetime.now(UTC))

    async def register(self, request: RegisterRequest, *, request_id: str) -> RegistrationResponse:
        await self._repository.ensure_ready()
        now = self._clock()
        normalized_email = normalize_email(str(request.email))
        await self._enforce_rate_limit(f"register:{normalized_email}", now=now)
        if await self._repository.find_user_by_email(normalized_email) is not None:
            raise RegistrationUnavailableError
        jurisdiction = await self._resolve_jurisdiction(request.cep)
        new_user = NewUserRecord(
            full_name=request.full_name,
            email=str(request.email),
            normalized_email=normalized_email,
            phone=request.phone,
            password_hash=self._passwords.hash(request.password.get_secret_value()),
            cpf_lookup_hash=lookup_digest(request.cpf, self._cpf_hmac_key),
            sector=request.sector,
            sector_catalog_version=SECTOR_CATALOG_VERSION,
            jurisdiction=jurisdiction,
            created_at=now,
        )
        try:
            user = await self._repository.create_user(new_user)
        except IdentityAlreadyExistsError as exc:
            raise RegistrationUnavailableError from exc
        await self._audit(
            action="USER_REGISTERED",
            outcome="SUCCESS",
            request_id=request_id,
            user_id=user.id,
            created_at=now,
        )
        return RegistrationResponse(user=self._public_user(user))

    async def login(self, request: LoginRequest, *, request_id: str) -> LoginResponse:
        await self._repository.ensure_ready()
        now = self._clock()
        normalized_email = normalize_email(str(request.email))
        await self._enforce_rate_limit(f"login:{normalized_email}", now=now)
        user = await self._repository.find_user_by_email(normalized_email)
        password = request.password.get_secret_value()
        if user is None:
            self._passwords.consume_dummy_verification(password)
            await self._audit(
                action="LOGIN_ATTEMPT",
                outcome="FAILURE",
                request_id=request_id,
                created_at=now,
            )
            raise InvalidCredentialsError

        password_valid = self._passwords.verify(user.password_hash, password)
        is_locked = user.locked_until is not None and user.locked_until > now
        if not password_valid or is_locked or not user.active:
            if not is_locked and user.active:
                attempts = user.failed_login_attempts + 1
                locked_until = (
                    now + self._lockout if attempts >= self._max_failed_attempts else None
                )
                await self._repository.set_login_failure(
                    user.id,
                    attempts=attempts,
                    locked_until=locked_until,
                    updated_at=now,
                )
            await self._audit(
                action="LOGIN_ATTEMPT",
                outcome="FAILURE",
                request_id=request_id,
                user_id=user.id,
                created_at=now,
            )
            raise InvalidCredentialsError

        await self._repository.reset_login_failures(user.id, updated_at=now)
        tokens, _session = await self._new_session(user.id, now=now)
        await self._audit(
            action="LOGIN_ATTEMPT",
            outcome="SUCCESS",
            request_id=request_id,
            user_id=user.id,
            created_at=now,
        )
        return LoginResponse(user=self._public_user(user), tokens=tokens)

    async def refresh(self, refresh_token: str, *, request_id: str) -> TokenResponse:
        await self._repository.ensure_ready()
        now = self._clock()
        expected_hash = self._tokens.digest(refresh_token)
        session = await self._repository.find_session_by_refresh_hash(expected_hash)
        if not self._session_is_active(session, now=now, refresh=True):
            raise InvalidSessionError
        assert session is not None
        user = await self._repository.find_user_by_id(session.user_id)
        if user is None or not user.active:
            raise InvalidSessionError

        access_token = self._tokens.generate()
        next_refresh_token = self._tokens.generate()
        access_expires_at = now + self._access_ttl
        refresh_expires_at = min(now + self._refresh_ttl, session.created_at + self._refresh_ttl)
        rotated = await self._repository.rotate_session(
            session.id,
            expected_refresh_hash=expected_hash,
            access_token_hash=self._tokens.digest(access_token),
            refresh_token_hash=self._tokens.digest(next_refresh_token),
            access_expires_at=access_expires_at,
            refresh_expires_at=refresh_expires_at,
            rotated_at=now,
        )
        if not rotated:
            raise InvalidSessionError
        await self._audit(
            action="SESSION_REFRESHED",
            outcome="SUCCESS",
            request_id=request_id,
            user_id=user.id,
            created_at=now,
        )
        return TokenResponse(
            access_token=access_token,
            refresh_token=next_refresh_token,
            expires_in=int(self._access_ttl.total_seconds()),
        )

    async def authenticate(self, access_token: str) -> tuple[UserRecord, SessionRecord]:
        await self._repository.ensure_ready()
        now = self._clock()
        session = await self._repository.find_session_by_access_hash(
            self._tokens.digest(access_token)
        )
        if not self._session_is_active(session, now=now, refresh=False):
            raise InvalidSessionError
        assert session is not None
        user = await self._repository.find_user_by_id(session.user_id)
        if user is None or not user.active:
            raise InvalidSessionError
        return user, session

    async def logout(self, session: SessionRecord, user: UserRecord, *, request_id: str) -> None:
        now = self._clock()
        await self._repository.revoke_session(session.id, revoked_at=now)
        await self._audit(
            action="SESSION_REVOKED",
            outcome="SUCCESS",
            request_id=request_id,
            user_id=user.id,
            created_at=now,
        )

    async def update_profile(
        self, user: UserRecord, update: ProfileUpdateRequest, *, request_id: str
    ) -> UserResponse:
        now = self._clock()
        changes: Document = {}
        for field in ("full_name", "phone"):
            value = getattr(update, field)
            if value is not None:
                changes[field] = value
        if update.sector is not None:
            changes["sector"] = update.sector.value
            changes["sector_catalog_version"] = SECTOR_CATALOG_VERSION
        if update.cep is not None:
            jurisdiction = await self._resolve_jurisdiction(update.cep)
            changes["jurisdiction"] = jurisdiction.model_dump(mode="python")
            changes["jurisdiction_confirmed"] = False
        elif update.jurisdiction_confirmed is not None:
            changes["jurisdiction_confirmed"] = update.jurisdiction_confirmed

        updated = await self._repository.update_profile(user.id, changes=changes, updated_at=now)
        if updated is None:
            raise UserNotFoundError
        await self._audit(
            action="MANAGER_PROFILE_UPDATED",
            outcome="SUCCESS",
            request_id=request_id,
            user_id=user.id,
            created_at=now,
        )
        return self._public_user(updated)

    async def _new_session(
        self, user_id: str, *, now: datetime
    ) -> tuple[TokenResponse, SessionRecord]:
        access_token = self._tokens.generate()
        refresh_token = self._tokens.generate()
        session = await self._repository.create_session(
            NewSessionRecord(
                user_id=user_id,
                access_token_hash=self._tokens.digest(access_token),
                refresh_token_hash=self._tokens.digest(refresh_token),
                access_expires_at=now + self._access_ttl,
                refresh_expires_at=now + self._refresh_ttl,
                created_at=now,
            )
        )
        return (
            TokenResponse(
                access_token=access_token,
                refresh_token=refresh_token,
                expires_in=int(self._access_ttl.total_seconds()),
            ),
            session,
        )

    async def _resolve_jurisdiction(self, cep: str) -> Jurisdiction:
        try:
            address = await self._cep_provider.lookup(cep)
        except CepNotFoundError as exc:
            raise CepNotFoundApplicationError from exc
        except CepProviderUnavailableError as exc:
            raise CepUnavailableApplicationError from exc
        return Jurisdiction(cep=cep, city=address.city, state=address.state.upper())

    @staticmethod
    def _session_is_active(session: SessionRecord | None, *, now: datetime, refresh: bool) -> bool:
        if session is None or session.revoked_at is not None:
            return False
        expires_at = session.refresh_expires_at if refresh else session.access_expires_at
        return expires_at > now

    @staticmethod
    def _public_user(user: UserRecord) -> UserResponse:
        return UserResponse(
            id=user.id,
            full_name=user.full_name,
            email=user.email,
            phone=user.phone,
            sector=user.sector,
            jurisdiction=user.jurisdiction,
            jurisdiction_confirmed=user.jurisdiction_confirmed,
            role=user.role,
            email_verified=user.email_verified,
            cpf_verification_status=user.cpf_verification_status,
            public_service_link_status=user.public_service_link_status,
            created_at=user.created_at,
        )

    async def _audit(
        self,
        *,
        action: str,
        outcome: str,
        request_id: str,
        created_at: datetime,
        user_id: str | None = None,
    ) -> None:
        await self._repository.add_audit_event(
            action=action,
            outcome=outcome,
            request_id=request_id,
            user_id=user_id,
            created_at=created_at,
        )

    async def _enforce_rate_limit(self, key_material: str, *, now: datetime) -> None:
        allowed = await self._repository.consume_rate_limit(
            self._tokens.digest(key_material),
            limit=self._rate_limit_attempts,
            window_expires_at=now + self._rate_limit_window,
            now=now,
        )
        if not allowed:
            raise AuthRateLimitedError
