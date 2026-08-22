"""Internal explicit materialization command; it never invents methodology."""

import argparse
import asyncio
import json
from pathlib import Path

from app.core.config import get_settings
from app.db.mongodb import MongoDatabaseManager
from app.modules.auth.models import Sector
from app.modules.climate_data.schemas import ScoreClassification
from app.modules.problems.factory import build_problem_service
from app.modules.problems.models import MaterializationSpec, PrioritizationSpec, RegionalGeometry


def _arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Materialize candidates and create an explicitly pending diagnostic."
    )
    parser.add_argument("--data-import-id", required=True)
    parser.add_argument("--entity-id", required=True)
    parser.add_argument("--jurisdiction-city", required=True)
    parser.add_argument("--jurisdiction-state", required=True)
    parser.add_argument("--mapping-version", required=True)
    parser.add_argument("--include-classification", action="append", required=True)
    parser.add_argument("--materialization-rule-version", required=True)
    parser.add_argument(
        "--regional-geometry-file",
        type=Path,
        help="Optional UTF-8 JSON file with versioned centroid, bounding box and boundary.",
    )
    parser.add_argument("--sector", choices=[sector.value for sector in Sector], required=True)
    parser.add_argument("--prioritization-run-version", required=True)
    return parser.parse_args()


async def _run() -> None:
    arguments = _arguments()
    regional_geometry = None
    if arguments.regional_geometry_file is not None:
        regional_geometry = RegionalGeometry.model_validate(
            json.loads(arguments.regional_geometry_file.read_text(encoding="utf-8"))
        )
    settings = get_settings()
    manager = MongoDatabaseManager(settings)
    await manager.connect()
    try:
        if manager.database is None:
            raise RuntimeError("MongoDB database was not initialized")
        service = build_problem_service(manager.database)
        materialization = await service.materialize(
            MaterializationSpec(
                data_import_id=arguments.data_import_id,
                entity_id=arguments.entity_id,
                jurisdiction_city=arguments.jurisdiction_city,
                jurisdiction_state=arguments.jurisdiction_state,
                mapping_version=arguments.mapping_version,
                included_classifications=[
                    ScoreClassification(value) for value in arguments.include_classification
                ],
                rule_version=arguments.materialization_rule_version,
                regional_geometry=regional_geometry,
            )
        )
        prioritization = await service.prioritize(
            PrioritizationSpec(
                materialization_run_id=materialization.id,
                sector=Sector(arguments.sector),
                run_version=arguments.prioritization_run_version,
            )
        )
        print(
            json.dumps(
                {
                    "materialization": materialization.model_dump(mode="json"),
                    "prioritization": prioritization.model_dump(mode="json"),
                },
                ensure_ascii=False,
                indent=2,
            )
        )
    finally:
        await manager.disconnect()


def main() -> None:
    asyncio.run(_run())


if __name__ == "__main__":
    main()
