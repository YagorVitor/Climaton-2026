"""Lifecycle-managed asynchronous MongoDB connection."""

from typing import Any, Protocol

from pymongo import AsyncMongoClient
from pymongo.asynchronous.database import AsyncDatabase
from pymongo.server_api import ServerApi

from app.core.config import Settings

Document = dict[str, Any]


class DatabaseManager(Protocol):
    """Narrow lifecycle/readiness port used by the application foundation."""

    async def connect(self) -> None: ...

    async def disconnect(self) -> None: ...

    async def ping(self) -> None: ...


class MongoDatabaseManager:
    """Own the PyMongo async client for exactly one application event loop."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self.client: AsyncMongoClient[Document] | None = None
        self.database: AsyncDatabase[Document] | None = None

    async def connect(self) -> None:
        """Create the lazy async client; readiness performs the network check."""

        self.client = AsyncMongoClient(
            self._settings.mongodb_uri.get_secret_value(),
            appname=self._settings.app_name,
            server_api=ServerApi("1"),
            serverSelectionTimeoutMS=self._settings.mongodb_server_selection_timeout_ms,
            connectTimeoutMS=self._settings.mongodb_connect_timeout_ms,
            tz_aware=True,
        )
        self.database = self.client[self._settings.mongodb_database]

    async def disconnect(self) -> None:
        """Release client resources during application shutdown."""

        if self.client is not None:
            await self.client.close()
        self.client = None
        self.database = None

    async def ping(self) -> None:
        """Check whether MongoDB can serve commands."""

        if self.client is None:
            raise RuntimeError("MongoDB client is not initialized")
        await self.client.admin.command("ping")
