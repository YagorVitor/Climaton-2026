"""Synchronize official IBGE meshes for entities in the latest climate import."""

import argparse
import asyncio
import json
from datetime import UTC, datetime

from pymongo import DESCENDING

from app.core.config import get_settings
from app.db.mongodb import MongoDatabaseManager
from app.integrations.ibge.geometries import IbgeGeometryProvider
from app.modules.problems.geometry import regional_geometry_from_geojson
from app.modules.problems.repository import MongoProblemRepository

MAPPING_VERSION = "ibge-malhas-v3-minima"
SOURCE_ID = "ibge-api-malhas-v3"


def _arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Import official IBGE meshes for public entities in the latest climate CSV."
    )
    parser.add_argument("--limit", type=int, default=100)
    return parser.parse_args()


async def _run() -> None:
    arguments = _arguments()
    if not 1 <= arguments.limit <= 100:
        raise ValueError("limit must be between 1 and 100")
    manager = MongoDatabaseManager(get_settings())
    await manager.connect()
    try:
        if manager.database is None:
            raise RuntimeError("MongoDB database was not initialized")
        latest_import = await manager.database["data_imports"].find_one(
            {"status": "COMPLETED"},
            {"_id": 1},
            sort=[("completed_at", DESCENDING), ("_id", DESCENDING)],
        )
        if latest_import is None:
            raise RuntimeError("No completed climate import is available")
        cursor = await manager.database["climate_assessments"].aggregate(
            [
                {
                    "$match": {
                        "data_import_id": latest_import["_id"],
                        "confidentiality_status": "P",
                        "is_consolidated": False,
                        "entity_id": {"$nin": [None, ""]},
                    }
                },
                {
                    "$group": {
                        "_id": "$entity_id",
                        "entity_name": {"$first": "$entity_name"},
                        "entity_type": {"$first": "$entity_type"},
                    }
                },
                {"$sort": {"entity_type": 1, "entity_name": 1}},
                {"$limit": arguments.limit},
            ]
        )
        entities = await cursor.to_list()
        provider = IbgeGeometryProvider()
        repository = MongoProblemRepository(manager.database)
        imported = 0
        failures: list[dict[str, str]] = []
        for entity in entities:
            entity_id = str(entity["_id"])
            try:
                payload = await provider.fetch(
                    entity_id=entity_id,
                    entity_type=str(entity["entity_type"]),
                )
                geometry = regional_geometry_from_geojson(
                    payload,
                    source_id=SOURCE_ID,
                    source_version=MAPPING_VERSION,
                )
                await repository.save_regional_geometry(
                    entity_id=entity_id,
                    mapping_version=MAPPING_VERSION,
                    geometry=geometry,
                    created_at=datetime.now(UTC),
                )
                imported += 1
            except Exception as exc:
                failures.append(
                    {
                        "entity_id": entity_id,
                        "entity_name": str(entity["entity_name"]),
                        "error_type": type(exc).__name__,
                    }
                )
        print(
            json.dumps(
                {
                    "mapping_version": MAPPING_VERSION,
                    "entities_found": len(entities),
                    "geometries_imported": imported,
                    "failures": failures,
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        if failures:
            raise RuntimeError("One or more IBGE geometries failed validation")
    finally:
        await manager.disconnect()


def main() -> None:
    asyncio.run(_run())


if __name__ == "__main__":
    main()
