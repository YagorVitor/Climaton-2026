"""Authorized action-plan review and deterministic progress endpoints."""

from typing import Annotated

from fastapi import APIRouter, Depends

from app.modules.action_plans.dependencies import get_action_plan_service
from app.modules.action_plans.schemas import (
    ActionPlanDecisionRequest,
    ActionPlanResponse,
    ActionPlanStepUpdateRequest,
)
from app.modules.action_plans.service import ActionPlanService
from app.modules.auth.dependencies import AuthenticatedIdentity, current_manager

router = APIRouter(prefix="/manager/action-plans")


@router.get("/{action_plan_id}", response_model=ActionPlanResponse)
async def get_action_plan(
    action_plan_id: str,
    identity: Annotated[AuthenticatedIdentity, Depends(current_manager)],
    service: Annotated[ActionPlanService, Depends(get_action_plan_service)],
) -> ActionPlanResponse:
    return ActionPlanResponse.from_record(await service.get(identity.user, action_plan_id))


@router.post("/{action_plan_id}/decision", response_model=ActionPlanResponse)
async def decide_action_plan(
    action_plan_id: str,
    payload: ActionPlanDecisionRequest,
    identity: Annotated[AuthenticatedIdentity, Depends(current_manager)],
    service: Annotated[ActionPlanService, Depends(get_action_plan_service)],
) -> ActionPlanResponse:
    plan = await service.decide(
        identity.user,
        action_plan_id,
        decision=payload.decision,
        comment=payload.review_comment,
    )
    return ActionPlanResponse.from_record(plan)


@router.patch("/{action_plan_id}/steps/{step_id}", response_model=ActionPlanResponse)
async def complete_action_plan_step(
    action_plan_id: str,
    step_id: str,
    payload: ActionPlanStepUpdateRequest,
    identity: Annotated[AuthenticatedIdentity, Depends(current_manager)],
    service: Annotated[ActionPlanService, Depends(get_action_plan_service)],
) -> ActionPlanResponse:
    del payload
    plan = await service.complete_step(identity.user, action_plan_id, step_id)
    return ActionPlanResponse.from_record(plan)
