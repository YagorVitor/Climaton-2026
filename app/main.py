"""FastAPI application factory and process entry point."""

import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Protocol

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import api_router
from app.core.config import Settings, get_settings
from app.core.errors import register_exception_handlers
from app.core.logging import RequestContextMiddleware, configure_logging
from app.db.mongodb import DatabaseManager, MongoDatabaseManager
from app.modules.action_plans.factory import build_action_plan_service
from app.modules.action_plans.service import ActionPlanService
from app.modules.ai.factory import build_diagnostic_ai_service
from app.modules.ai.service import DiagnosticAiService
from app.modules.assistant.factory import build_regional_assistant
from app.modules.assistant.service import RegionalAssistantService
from app.modules.auth.factory import build_identity_service
from app.modules.auth.service import IdentityService
from app.modules.benchmarks.factory import build_benchmark_service
from app.modules.benchmarks.service import BenchmarkService
from app.modules.chat.factory import build_chat_service
from app.modules.chat.service import ChatService
from app.modules.problems.factory import build_problem_service
from app.modules.problems.service import ProblemService
from app.modules.questionnaires.factory import build_questionnaire_service
from app.modules.questionnaires.service import QuestionnaireService
from app.modules.resolutions.factory import build_resolution_service
from app.modules.resolutions.service import ResolutionService

API_V1_PREFIX = "/api/v1"
logger = logging.getLogger(__name__)


class QueueProcessor(Protocol):
    async def process_next(self) -> object | None: ...


async def _run_embedded_worker(processor: QueueProcessor, *, worker_name: str) -> None:
    """Continuously drain one Mongo-backed queue in the local development process."""

    while True:
        try:
            processed = await processor.process_next()
            await asyncio.sleep(0 if processed is not None else 1)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.error(
                "embedded worker iteration failed",
                extra={"worker_name": worker_name, "error_type": type(exc).__name__},
            )
            await asyncio.sleep(2)


def create_app(
    settings: Settings | None = None,
    database_manager: DatabaseManager | None = None,
    identity_service: IdentityService | None = None,
    problem_service: ProblemService | None = None,
    diagnostic_ai_service: DiagnosticAiService | None = None,
    questionnaire_service: QuestionnaireService | None = None,
    action_plan_service: ActionPlanService | None = None,
    chat_service: ChatService | None = None,
    resolution_service: ResolutionService | None = None,
    benchmark_service: BenchmarkService | None = None,
    regional_assistant: RegionalAssistantService | None = None,
) -> FastAPI:
    """Build an application with injectable infrastructure for deterministic tests."""

    runtime_settings = settings or get_settings()
    database = database_manager or MongoDatabaseManager(runtime_settings)
    configure_logging(runtime_settings.log_level)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        worker_tasks: list[asyncio.Task[None]] = []
        await database.connect()
        app.state.database = database
        app.state.regional_assistant = regional_assistant
        if (
            regional_assistant is None
            and isinstance(database, MongoDatabaseManager)
            and database.database is not None
        ):
            app.state.regional_assistant = build_regional_assistant(
                runtime_settings, database.database
            )
        if identity_service is not None:
            app.state.identity_service = identity_service
        elif isinstance(database, MongoDatabaseManager):
            if database.database is None:
                raise RuntimeError("MongoDB database was not initialized")
            app.state.identity_service = build_identity_service(runtime_settings, database.database)
        else:
            app.state.identity_service = None
        if problem_service is not None:
            app.state.problem_service = problem_service
        elif isinstance(database, MongoDatabaseManager):
            if database.database is None:
                raise RuntimeError("MongoDB database was not initialized")
            app.state.problem_service = build_problem_service(database.database)
        else:
            app.state.problem_service = None
        if diagnostic_ai_service is not None:
            app.state.diagnostic_ai_service = diagnostic_ai_service
        elif isinstance(database, MongoDatabaseManager):
            if database.database is None or not isinstance(
                app.state.problem_service, ProblemService
            ):
                raise RuntimeError("Diagnostic AI dependencies were not initialized")
            app.state.diagnostic_ai_service = build_diagnostic_ai_service(
                runtime_settings,
                database.database,
                app.state.problem_service,
            )
        else:
            app.state.diagnostic_ai_service = None
        if questionnaire_service is not None:
            app.state.chat_service = chat_service
            app.state.action_plan_service = action_plan_service
            app.state.questionnaire_service = questionnaire_service
        elif isinstance(database, MongoDatabaseManager):
            if database.database is None or not isinstance(
                app.state.problem_service, ProblemService
            ):
                raise RuntimeError("Questionnaire dependencies were not initialized")
            app.state.chat_service = chat_service or build_chat_service(
                runtime_settings,
                database.database,
            )
            app.state.action_plan_service = action_plan_service or build_action_plan_service(
                runtime_settings,
                database.database,
                app.state.chat_service,
            )
            app.state.questionnaire_service = build_questionnaire_service(
                runtime_settings,
                database.database,
                app.state.problem_service,
                app.state.action_plan_service,
            )
        else:
            app.state.questionnaire_service = None
            app.state.action_plan_service = action_plan_service
            app.state.chat_service = chat_service
        if resolution_service is not None:
            app.state.resolution_service = resolution_service
        elif (
            isinstance(database, MongoDatabaseManager)
            and database.database is not None
            and isinstance(app.state.action_plan_service, ActionPlanService)
        ):
            app.state.resolution_service = build_resolution_service(
                runtime_settings,
                database.database,
                app.state.action_plan_service,
                app.state.chat_service if isinstance(app.state.chat_service, ChatService) else None,
            )
        else:
            app.state.resolution_service = None
        if benchmark_service is not None:
            app.state.benchmark_service = benchmark_service
        elif (
            isinstance(database, MongoDatabaseManager)
            and database.database is not None
            and isinstance(app.state.problem_service, ProblemService)
        ):
            app.state.benchmark_service = build_benchmark_service(
                runtime_settings,
                database.database,
                app.state.problem_service,
            )
        else:
            app.state.benchmark_service = None
        if (
            runtime_settings.app_env == "local"
            and runtime_settings.embedded_workers_enabled
            and isinstance(app.state.action_plan_service, ActionPlanService)
            and isinstance(app.state.resolution_service, ResolutionService)
        ):
            worker_tasks = [
                asyncio.create_task(
                    _run_embedded_worker(
                        app.state.action_plan_service,
                        worker_name="action_plans",
                    )
                ),
                asyncio.create_task(
                    _run_embedded_worker(
                        app.state.resolution_service,
                        worker_name="resolution_reports",
                    )
                ),
            ]
        try:
            yield
        finally:
            for task in worker_tasks:
                task.cancel()
            if worker_tasks:
                await asyncio.gather(*worker_tasks, return_exceptions=True)
            await database.disconnect()

    application = FastAPI(
        title=runtime_settings.app_name,
        version=runtime_settings.app_version,
        debug=runtime_settings.debug,
        lifespan=lifespan,
    )
    application.state.settings = runtime_settings
    register_exception_handlers(application)
    application.include_router(api_router, prefix=API_V1_PREFIX)

    if runtime_settings.cors_allowed_origins:
        application.add_middleware(
            CORSMiddleware,
            allow_origins=runtime_settings.cors_allowed_origins,
            allow_credentials=runtime_settings.cors_allow_credentials,
            allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
            allow_headers=["Authorization", "Content-Type", "Idempotency-Key", "X-Request-ID"],
        )
    application.add_middleware(RequestContextMiddleware)
    return application


app = create_app()
