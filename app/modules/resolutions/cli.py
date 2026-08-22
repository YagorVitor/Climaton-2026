"""Internal worker entry point for one queued private resolution report."""

import argparse
import asyncio

from app.core.config import get_settings
from app.db.mongodb import MongoDatabaseManager
from app.modules.action_plans.factory import build_action_plan_service
from app.modules.chat.factory import build_chat_service
from app.modules.resolutions.factory import build_resolution_service


def _arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Process queued resolution report jobs.")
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
        chat_service = build_chat_service(settings, manager.database)
        action_plan_service = build_action_plan_service(
            settings,
            manager.database,
            chat_service,
        )
        service = build_resolution_service(
            settings,
            manager.database,
            action_plan_service,
            chat_service,
        )
        resolution = await service.process_next()
        print("no_job" if resolution is None else resolution.id)
    finally:
        await manager.disconnect()


def main() -> None:
    asyncio.run(_run())


if __name__ == "__main__":
    main()
