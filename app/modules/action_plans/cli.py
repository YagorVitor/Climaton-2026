"""Internal worker entry point for one or more queued action plans."""

import argparse
import asyncio

from app.core.config import get_settings
from app.db.mongodb import MongoDatabaseManager
from app.modules.action_plans.factory import build_action_plan_service


def _arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Process queued action-plan generation jobs.")
    parser.add_argument(
        "--once",
        action="store_true",
        help="Process at most one job and exit (the only supported MVP mode).",
    )
    return parser.parse_args()


async def _run() -> None:
    arguments = _arguments()
    if not arguments.once:
        raise SystemExit("Use --once; continuous supervision is an operational concern.")
    settings = get_settings()
    manager = MongoDatabaseManager(settings)
    await manager.connect()
    try:
        if manager.database is None:
            raise RuntimeError("MongoDB database was not initialized.")
        service = build_action_plan_service(settings, manager.database)
        plan = await service.process_next()
        print("no_job" if plan is None else plan.id)
    finally:
        await manager.disconnect()


def main() -> None:
    asyncio.run(_run())


if __name__ == "__main__":
    main()
