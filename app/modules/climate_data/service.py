"""Application service for deterministic climate CSV ingestion."""

from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

from app.modules.climate_data.parser import ClimateCsvParser
from app.modules.climate_data.repository import ClimateDataRepository
from app.modules.climate_data.schemas import ImportOutcome


class ClimateDataIngestionService:
    def __init__(
        self,
        *,
        parser: ClimateCsvParser,
        repository: ClimateDataRepository,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self._parser = parser
        self._repository = repository
        self._clock = clock or (lambda: datetime.now(UTC))

    async def ingest(self, file_path: Path, *, source_name: str | None = None) -> ImportOutcome:
        parsed = self._parser.parse(file_path, source_name=source_name)
        return await self._repository.persist_import(parsed, imported_at=self._clock())
