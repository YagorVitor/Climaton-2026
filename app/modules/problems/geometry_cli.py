"""Import one explicit, versioned regional geometry without changing a ranking run."""

import argparse
import asyncio
import json
from pathlib import Path

from app.core.config import get_settings
from app.db.mongodb import MongoDatabaseManager
from app.modules.problems.factory import build_problem_service
from app.modules.problems.geometry import regional_geometry_from_geojson
from app.modules.problems.models import RegionalGeometry


def _arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Validate and persist a regional geometry for an existing mapping version."
    )
    parser.add_argument("--entity-id", required=True)
    parser.add_argument("--mapping-version", required=True)
    parser.add_argument("--geometry-file", required=True, type=Path)
    parser.add_argument("--source-id")
    parser.add_argument("--source-version")
    return parser.parse_args()


async def _run() -> None:
    arguments = _arguments()
    payload = json.loads(arguments.geometry_file.read_text(encoding="utf-8"))
    if isinstance(payload, dict) and {"centroid", "bounding_box", "source_id"} <= payload.keys():
        geometry = RegionalGeometry.model_validate(payload)
    else:
        if not arguments.source_id or not arguments.source_version:
            raise ValueError("GeoJSON input requires --source-id and --source-version provenance")
        geometry = regional_geometry_from_geojson(
            payload,
            source_id=arguments.source_id,
            source_version=arguments.source_version,
        )
    manager = MongoDatabaseManager(get_settings())
    await manager.connect()
    try:
        if manager.database is None:
            raise RuntimeError("MongoDB database was not initialized")
        persisted = await build_problem_service(manager.database).register_regional_geometry(
            entity_id=arguments.entity_id,
            mapping_version=arguments.mapping_version,
            geometry=geometry,
        )
        print(persisted.model_dump_json(indent=2))
    finally:
        await manager.disconnect()


def main() -> None:
    asyncio.run(_run())


if __name__ == "__main__":
    main()
