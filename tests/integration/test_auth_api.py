from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from httpx2 import ASGITransport, AsyncClient

from app.core.config import Settings
from app.core.security import OpaqueTokenManager, PasswordManager
from app.main import create_app
from app.modules.auth.models import Role
from app.modules.auth.service import IdentityService
from tests.auth_fakes import FakeCepProvider, InMemoryIdentityRepository
from tests.conftest import FakeDatabaseManager


def _synthetic_cpf(base: str) -> str:
    digits = [int(value) for value in base]
    for length in (9, 10):
        subtotal = sum(digits[index] * (length + 1 - index) for index in range(length))
        remainder = (subtotal * 10) % 11
        digits.append(0 if remainder == 10 else remainder)
    return "".join(str(value) for value in digits)


def _payload(*, email: str = "manager@example.com", cpf_base: str = "246813579") -> dict[str, str]:
    return {
        "full_name": "Gestora Sintética",
        "cpf": _synthetic_cpf(cpf_base),
        "email": email,
        "phone": "(61) 91234-5678",
        "password": "synthetic-password-strong",
        "cep": "70040-900",
        "sector": "meio_ambiente",
    }


@asynccontextmanager
async def _client(
    repository: InMemoryIdentityRepository,
) -> AsyncIterator[AsyncClient]:
    settings = Settings(_env_file=None, app_env="test", log_level="CRITICAL")
    service = IdentityService(
        repository=repository,
        cep_provider=FakeCepProvider(),
        password_manager=PasswordManager(time_cost=1, memory_cost=8_192, parallelism=1),
        token_manager=OpaqueTokenManager(settings.auth_token_hmac_key.get_secret_value()),
        cpf_hmac_key=settings.cpf_lookup_hmac_key.get_secret_value(),
        access_token_ttl_seconds=settings.access_token_ttl_seconds,
        refresh_token_ttl_seconds=settings.refresh_token_ttl_seconds,
        max_failed_attempts=settings.auth_max_failed_attempts,
        lockout_seconds=settings.auth_lockout_seconds,
        rate_limit_attempts=settings.auth_rate_limit_attempts,
        rate_limit_window_seconds=settings.auth_rate_limit_window_seconds,
    )
    application = create_app(settings, FakeDatabaseManager(), service)
    transport = ASGITransport(app=application, raise_app_exceptions=False)
    async with (
        application.router.lifespan_context(application),
        AsyncClient(transport=transport, base_url="http://testserver") as client,
    ):
        yield client


async def test_complete_registration_session_and_profile_flow() -> None:
    repository = InMemoryIdentityRepository()
    payload = _payload()
    async with _client(repository) as client:
        registration = await client.post("/api/v1/auth/register", json=payload)
        assert registration.status_code == 201
        registration_body = registration.json()
        assert registration_body["user"]["jurisdiction"] == {
            "cep": "70040900",
            "city": "Brasília",
            "state": "DF",
        }
        assert registration_body["user"]["jurisdiction_confirmed"] is False
        assert registration_body["user"]["cpf_verification_status"] == "LOCAL_ONLY"
        assert payload["cpf"] not in registration.text
        assert payload["password"] not in registration.text

        duplicate = await client.post("/api/v1/auth/register", json=payload)
        assert duplicate.status_code == 409
        assert duplicate.json()["error"]["code"] == "REGISTRATION_UNAVAILABLE"

        rejected = await client.post(
            "/api/v1/auth/login",
            json={"email": payload["email"], "password": "incorrect"},
        )
        assert rejected.status_code == 401
        assert rejected.json()["error"]["code"] == "INVALID_CREDENTIALS"

        login = await client.post(
            "/api/v1/auth/login",
            json={"email": payload["email"], "password": payload["password"]},
        )
        assert login.status_code == 200
        tokens = login.json()["tokens"]
        access_headers = {"Authorization": f"Bearer {tokens['access_token']}"}

        changed_cep = await client.patch(
            "/api/v1/manager/profile",
            json={"cep": "01001-000"},
            headers=access_headers,
        )
        assert changed_cep.status_code == 200
        assert changed_cep.json()["jurisdiction"]["state"] == "SP"
        assert changed_cep.json()["jurisdiction_confirmed"] is False

        confirmed = await client.patch(
            "/api/v1/manager/profile",
            json={"jurisdiction_confirmed": True},
            headers=access_headers,
        )
        assert confirmed.status_code == 200
        assert confirmed.json()["jurisdiction_confirmed"] is True

        refreshed = await client.post(
            "/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]}
        )
        assert refreshed.status_code == 200
        next_tokens = refreshed.json()
        assert next_tokens["refresh_token"] != tokens["refresh_token"]

        old_access = await client.patch(
            "/api/v1/manager/profile",
            json={"sector": "infraestrutura"},
            headers=access_headers,
        )
        assert old_access.status_code == 401

        next_headers = {"Authorization": f"Bearer {next_tokens['access_token']}"}
        logout = await client.post("/api/v1/auth/logout", headers=next_headers)
        assert logout.status_code == 204
        revoked = await client.patch(
            "/api/v1/manager/profile",
            json={"sector": "infraestrutura"},
            headers=next_headers,
        )
        assert revoked.status_code == 401

    stored_user = next(iter(repository.users.values()))
    assert stored_user.cpf_lookup_hash != payload["cpf"]
    assert payload["cpf"] not in repr(repository.audit_events)
    assert {event["action"] for event in repository.audit_events} >= {
        "USER_REGISTERED",
        "LOGIN_ATTEMPT",
        "SESSION_REFRESHED",
        "SESSION_REVOKED",
        "MANAGER_PROFILE_UPDATED",
    }


async def test_manager_profile_rejects_missing_token_and_admin_role() -> None:
    repository = InMemoryIdentityRepository()
    payload = _payload(email="admin@example.com", cpf_base="135792468")
    async with _client(repository) as client:
        missing = await client.patch("/api/v1/manager/profile", json={"sector": "infraestrutura"})
        assert missing.status_code == 401

        registration = await client.post("/api/v1/auth/register", json=payload)
        user_id = registration.json()["user"]["id"]
        repository.set_role(user_id, Role.ADMIN)
        login = await client.post(
            "/api/v1/auth/login",
            json={"email": payload["email"], "password": payload["password"]},
        )
        token = login.json()["tokens"]["access_token"]

        forbidden = await client.patch(
            "/api/v1/manager/profile",
            json={"sector": "infraestrutura"},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert forbidden.status_code == 403
        assert forbidden.json()["error"]["code"] == "FORBIDDEN"


async def test_login_lockout_and_persistent_rate_limit() -> None:
    repository = InMemoryIdentityRepository()
    payload = _payload()
    async with _client(repository) as client:
        assert (await client.post("/api/v1/auth/register", json=payload)).status_code == 201
        for _attempt in range(5):
            response = await client.post(
                "/api/v1/auth/login",
                json={"email": payload["email"], "password": "incorrect"},
            )
            assert response.status_code == 401

        locked = await client.post(
            "/api/v1/auth/login",
            json={"email": payload["email"], "password": payload["password"]},
        )
        assert locked.status_code == 401

        for _attempt in range(10):
            response = await client.post(
                "/api/v1/auth/login",
                json={"email": "absent@example.com", "password": "incorrect"},
            )
            assert response.status_code == 401
        rate_limited = await client.post(
            "/api/v1/auth/login",
            json={"email": "absent@example.com", "password": "incorrect"},
        )
        assert rate_limited.status_code == 429
        assert rate_limited.json()["error"]["code"] == "AUTH_RATE_LIMITED"
