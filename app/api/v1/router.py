"""Top-level router for API version 1."""

from fastapi import APIRouter

from app.modules.action_plans.router import router as action_plans_router
from app.modules.assistant.router import router as assistant_router
from app.modules.auth.router import router as auth_router
from app.modules.benchmarks.router import router as benchmarks_router
from app.modules.chat.router import router as chat_router
from app.modules.problems.router import public_router as public_problems_router
from app.modules.problems.router import router as problems_router
from app.modules.questionnaires.router import router as questionnaires_router
from app.modules.resolutions.router import router as resolutions_router
from app.modules.system.router import router as system_router
from app.modules.users.router import router as users_router

api_router = APIRouter()
api_router.include_router(system_router, tags=["system"])
api_router.include_router(auth_router, tags=["authentication"])
api_router.include_router(assistant_router, tags=["regional assistant"])
api_router.include_router(users_router, tags=["manager"])
api_router.include_router(problems_router, tags=["manager problems"])
api_router.include_router(public_problems_router, tags=["public problems"])
api_router.include_router(questionnaires_router, tags=["manager questionnaires"])
api_router.include_router(action_plans_router, tags=["manager action plans"])
api_router.include_router(chat_router, tags=["manager chat"])
api_router.include_router(resolutions_router, tags=["manager resolutions"])
api_router.include_router(benchmarks_router, tags=["benchmarks"])
