from collections.abc import AsyncIterator

import pytest
from httpx2 import ASGITransport, AsyncClient

from app.core.config import Settings
from app.db.mongodb import DatabaseManager
from app.main import create_app


class FakeDatabaseManager:
    def __init__(self, *, ping_error: Exception | None = None) -> None:
        self.ping_error = ping_error
        self.connect_calls = 0
        self.disconnect_calls = 0
        self.ping_calls = 0

    async def connect(self) -> None:
        self.connect_calls += 1

    async def disconnect(self) -> None:
        self.disconnect_calls += 1

    async def ping(self) -> None:
        self.ping_calls += 1
        if self.ping_error is not None:
            raise self.ping_error


@pytest.fixture
def settings() -> Settings:
    return Settings(_env_file=None, app_env="test", log_level="CRITICAL")


@pytest.fixture
def database() -> FakeDatabaseManager:
    return FakeDatabaseManager()


@pytest.fixture
async def client(settings: Settings, database: DatabaseManager) -> AsyncIterator[AsyncClient]:
    application = create_app(settings, database)
    transport = ASGITransport(app=application, raise_app_exceptions=False)
    async with (
        application.router.lifespan_context(application),
        AsyncClient(transport=transport, base_url="http://testserver") as test_client,
    ):
        yield test_client
