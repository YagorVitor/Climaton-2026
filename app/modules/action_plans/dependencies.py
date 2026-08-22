"""Action-plan service dependency for authenticated manager routes."""

from fastapi import Request

from app.core.errors import ServiceUnavailableError
from app.modules.action_plans.service import ActionPlanService


async def get_action_plan_service(request: Request) -> ActionPlanService:
    service = getattr(request.app.state, "action_plan_service", None)
    if not isinstance(service, ActionPlanService):
        raise ServiceUnavailableError
    return service
