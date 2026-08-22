"""Internal command-line entry point for the approved climate CSV import."""

import argparse
import asyncio
import json
from pathlib import Path

from app.core.config import get_settings
from app.db.mongodb import MongoDatabaseManager
from app.modules.climate_data.parser import ClimateCsvParser
from app.modules.climate_data.repository import MongoClimateDataRepository
from app.modules.climate_data.service import ClimateDataIngestionService


def _arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Import a versioned climate assessment CSV.")
    parser.add_argument("file", type=Path)
    parser.add_argument("--source-name")
    return parser.parse_args()


async def _run() -> None:
    arguments = _arguments()
    settings = get_settings()
    manager = MongoDatabaseManager(settings)
    await manager.connect()
    try:
        if manager.database is None:
            raise RuntimeError("MongoDB database was not initialized.")
        service = ClimateDataIngestionService(
            parser=ClimateCsvParser(
                expected_items_per_entity=settings.climate_expected_items_per_entity
            ),
            repository=MongoClimateDataRepository(manager.database),
        )
        outcome = await service.ingest(arguments.file, source_name=arguments.source_name)
        print(json.dumps(outcome.model_dump(mode="json"), ensure_ascii=False, indent=2))
    finally:
        await manager.disconnect()


def main() -> None:
    asyncio.run(_run())


if __name__ == "__main__":
    main()
