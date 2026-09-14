from fastapi import FastAPI
from httpx2 import ASGITransport, AsyncClient
from pymongo.errors import ServerSelectionTimeoutError

from app.core.config import Settings
from app.db.mongodb import DatabaseManager
from app.main import create_app
from tests.conftest import FakeDatabaseManager


async def test_lifespan_connects_and_disconnects_database(
    settings: Settings, database: FakeDatabaseManager
) -> None:
    assert database.connect_calls == 0
    application = create_app(settings, database)

    async with application.router.lifespan_context(application):
        assert database.connect_calls == 1
        assert database.disconnect_calls == 0

    assert database.disconnect_calls == 1


async def test_health_is_versioned_and_does_not_ping_database(
    client: AsyncClient, database: FakeDatabaseManager
) -> None:
    response = await client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    assert response.headers["x-request-id"]
    assert database.ping_calls == 0


async def test_openapi_exposes_foundation_under_v1(client: AsyncClient) -> None:
    response = await client.get("/openapi.json")

    assert response.status_code == 200
    assert set(response.json()["paths"]) == {
        "/api/v1/auth/login",
        "/api/v1/auth/me",
        "/api/v1/manager/assistant/context",
        "/api/v1/manager/assistant/questions",
        "/api/v1/auth/logout",
        "/api/v1/auth/refresh",
        "/api/v1/auth/register",
        "/api/v1/health",
        "/api/v1/manager/action-plans/{action_plan_id}",
        "/api/v1/manager/action-plans/{action_plan_id}/decision",
        "/api/v1/manager/action-plans/{action_plan_id}/steps/{step_id}",
        "/api/v1/manager/action-plans/{action_plan_id}/chat/messages",
        "/api/v1/manager/action-plans/{action_plan_id}/resolution",
        "/api/v1/manager/geospatial-context",
        "/api/v1/manager/prioritizations/{run_id}/selection",
        "/api/v1/manager/problems",
        "/api/v1/manager/problems/top",
        "/api/v1/manager/problems/{problem_id}",
        "/api/v1/manager/problems/{problem_id}/benchmarks",
        "/api/v1/manager/problems/{problem_id}/questionnaire",
        "/api/v1/manager/profile",
        "/api/v1/manager/questionnaires/{questionnaire_id}/answers",
        "/api/v1/manager/resolutions/{resolution_id}/benchmark",
        "/api/v1/public/benchmarks",
        "/api/v1/public/problems",
        "/api/v1/ready",
        "/api/v1/review/benchmark-cases/{case_id}/decision",
        "/api/v1/review/benchmark-cases",
        "/api/v1/review/benchmark-cases/{case_id}",
    }


async def test_ready_pings_database(client: AsyncClient, database: FakeDatabaseManager) -> None:
    response = await client.get("/api/v1/ready", headers={"X-Request-ID": "trace-123"})

    assert response.status_code == 200
    assert response.json() == {"status": "ready"}
    assert response.headers["x-request-id"] == "trace-123"
    assert database.ping_calls == 1


async def test_ready_returns_sanitized_standard_error_when_database_fails(
    settings: Settings,
) -> None:
    database: DatabaseManager = FakeDatabaseManager(
        ping_error=RuntimeError("sensitive internal database detail")
    )
    application = create_app(settings, database)
    transport = ASGITransport(app=application, raise_app_exceptions=False)

    async with (
        application.router.lifespan_context(application),
        AsyncClient(transport=transport, base_url="http://testserver") as client,
    ):
        response = await client.get("/api/v1/ready", headers={"X-Request-ID": "trace-503"})

    assert response.status_code == 503
    assert response.headers["x-request-id"] == "trace-503"
    assert response.json() == {
        "error": {
            "code": "SERVICE_UNAVAILABLE",
            "message": "An essential service is temporarily unavailable.",
            "request_id": "trace-503",
        }
    }
    assert "sensitive" not in response.text


async def test_invalid_request_id_is_replaced(client: AsyncClient) -> None:
    response = await client.get("/api/v1/health", headers={"X-Request-ID": "invalid id!"})

    assert response.status_code == 200
    assert response.headers["x-request-id"] != "invalid id!"


async def test_not_found_uses_standard_error_contract(client: AsyncClient) -> None:
    response = await client.get("/api/v1/does-not-exist", headers={"X-Request-ID": "trace-404"})

    assert response.status_code == 404
    assert response.json() == {
        "error": {
            "code": "HTTP_ERROR",
            "message": "Not Found",
            "request_id": "trace-404",
        }
    }


async def test_validation_uses_standard_error_contract(settings: Settings) -> None:
    database = FakeDatabaseManager()
    application: FastAPI = create_app(settings, database)

    @application.get("/api/v1/validated")
    async def validated(limit: int) -> dict[str, int]:
        return {"limit": limit}

    transport = ASGITransport(app=application, raise_app_exceptions=False)
    async with (
        application.router.lifespan_context(application),
        AsyncClient(transport=transport, base_url="http://testserver") as client,
    ):
        response = await client.get(
            "/api/v1/validated?limit=invalid",
            headers={"X-Request-ID": "trace-422"},
        )

    assert response.status_code == 422
    body = response.json()
    assert body["error"]["code"] == "VALIDATION_ERROR"
    assert body["error"]["request_id"] == "trace-422"
    assert body["error"]["details"][0]["location"] == ["query", "limit"]


async def test_unexpected_error_is_sanitized(settings: Settings) -> None:
    database = FakeDatabaseManager()
    application: FastAPI = create_app(settings, database)

    @application.get("/api/v1/test-error")
    async def raise_error() -> None:
        raise RuntimeError("sensitive internal detail")

    transport = ASGITransport(app=application, raise_app_exceptions=False)
    async with (
        application.router.lifespan_context(application),
        AsyncClient(transport=transport, base_url="http://testserver") as client,
    ):
        response = await client.get("/api/v1/test-error", headers={"X-Request-ID": "trace-500"})

    assert response.status_code == 500
    assert response.json() == {
        "error": {
            "code": "INTERNAL_ERROR",
            "message": "An unexpected error occurred.",
            "request_id": "trace-500",
        }
    }
    assert "sensitive" not in response.text


async def test_database_driver_error_returns_sanitized_service_unavailable(
    settings: Settings,
) -> None:
    database = FakeDatabaseManager()
    application: FastAPI = create_app(settings, database)

    @application.get("/api/v1/test-database-error")
    async def raise_database_error() -> None:
        raise ServerSelectionTimeoutError("sensitive internal database detail")

    transport = ASGITransport(app=application, raise_app_exceptions=False)
    async with (
        application.router.lifespan_context(application),
        AsyncClient(transport=transport, base_url="http://testserver") as client,
    ):
        response = await client.get(
            "/api/v1/test-database-error",
            headers={"X-Request-ID": "trace-database-503"},
        )

    assert response.status_code == 503
    assert response.json() == {
        "error": {
            "code": "SERVICE_UNAVAILABLE",
            "message": "An essential service is temporarily unavailable.",
            "request_id": "trace-database-503",
        }
    }
    assert "sensitive" not in response.text


async def test_cors_uses_explicit_allowlist() -> None:
    settings = Settings(
        _env_file=None,
        app_env="test",
        log_level="CRITICAL",
        cors_allowed_origins=["https://gestor.example.gov.br"],
    )
    database = FakeDatabaseManager()
    application = create_app(settings, database)
    transport = ASGITransport(app=application, raise_app_exceptions=False)

    async with (
        application.router.lifespan_context(application),
        AsyncClient(transport=transport, base_url="http://testserver") as client,
    ):
        allowed = await client.get(
            "/api/v1/health", headers={"Origin": "https://gestor.example.gov.br"}
        )
        denied = await client.get("/api/v1/health", headers={"Origin": "https://untrusted.example"})

    assert allowed.headers["access-control-allow-origin"] == "https://gestor.example.gov.br"
    assert "access-control-allow-origin" not in denied.headers
