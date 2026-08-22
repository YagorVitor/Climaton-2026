from typing import Any

import pytest

from app.core.config import Settings
from app.db import mongodb
from app.db.indexes import (
    ensure_action_plan_indexes,
    ensure_chat_indexes,
    ensure_resolution_indexes,
)


class FakeAdmin:
    def __init__(self) -> None:
        self.commands: list[str] = []

    async def command(self, command: str) -> None:
        self.commands.append(command)


class FakeAsyncMongoClient:
    last_instance: "FakeAsyncMongoClient | None" = None

    def __init__(self, uri: str, **options: Any) -> None:
        self.uri = uri
        self.options = options
        self.admin = FakeAdmin()
        self.closed = False
        self.databases: dict[str, object] = {}
        FakeAsyncMongoClient.last_instance = self

    def __getitem__(self, name: str) -> object:
        return self.databases.setdefault(name, object())

    async def close(self) -> None:
        self.closed = True


class FakeIndexCollection:
    def __init__(self) -> None:
        self.create_calls = 0

    async def create_indexes(self, _indexes: object) -> None:
        self.create_calls += 1


class FakeIndexDatabase:
    def __init__(self) -> None:
        self.collections: dict[str, FakeIndexCollection] = {}

    def __getitem__(self, name: str) -> FakeIndexCollection:
        return self.collections.setdefault(name, FakeIndexCollection())


@pytest.mark.asyncio
async def test_mongodb_manager_owns_async_client_lifecycle(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(mongodb, "AsyncMongoClient", FakeAsyncMongoClient)
    settings = Settings(
        _env_file=None,
        app_env="test",
        mongodb_uri="mongodb://db.internal:27017",
        mongodb_database="climaton_test",
    )
    manager = mongodb.MongoDatabaseManager(settings)

    await manager.connect()
    await manager.ping()

    client = FakeAsyncMongoClient.last_instance
    assert client is not None
    assert client.uri == "mongodb://db.internal:27017"
    assert client.admin.commands == ["ping"]
    assert manager.database is client.databases["climaton_test"]

    await manager.disconnect()

    assert client.closed is True
    assert manager.client is None
    assert manager.database is None


@pytest.mark.asyncio
async def test_ping_requires_initialized_client() -> None:
    manager = mongodb.MongoDatabaseManager(Settings(_env_file=None, app_env="test"))

    with pytest.raises(RuntimeError, match="not initialized"):
        await manager.ping()


async def test_action_plan_and_chat_indexes_stay_in_their_own_initializers() -> None:
    database = FakeIndexDatabase()

    await ensure_action_plan_indexes(database)  # type: ignore[arg-type]

    assert set(database.collections) == {"action_plans", "action_plan_jobs"}

    database = FakeIndexDatabase()
    await ensure_chat_indexes(database)  # type: ignore[arg-type]

    assert set(database.collections) == {"chat_sessions", "chat_messages"}

    database = FakeIndexDatabase()
    await ensure_resolution_indexes(database)  # type: ignore[arg-type]

    assert set(database.collections) == {"resolutions", "resolution_report_jobs"}
