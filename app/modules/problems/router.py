"""Manager problem ranking, detail, and human selection endpoints."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request

from app.modules.auth.dependencies import AuthenticatedIdentity, current_manager
from app.modules.problems.dependencies import get_problem_service
from app.modules.problems.schemas import (
    DiagnosticResponse,
    ManagerGeospatialContextResponse,
    ProblemDetailResponse,
    PublicProblemListResponse,
    SelectionRequest,
    SelectionResponse,
)
from app.modules.problems.service import ProblemService

router = APIRouter(prefix="/manager")
public_router = APIRouter(prefix="/public")


@public_router.get("/problems", response_model=PublicProblemListResponse)
async def public_problems(
    service: Annotated[ProblemService, Depends(get_problem_service)],
    region_limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> PublicProblemListResponse:
    return await service.public_problems(region_limit=region_limit)


@router.get("/geospatial-context", response_model=ManagerGeospatialContextResponse)
async def geospatial_context(
    identity: Annotated[AuthenticatedIdentity, Depends(current_manager)],
    service: Annotated[ProblemService, Depends(get_problem_service)],
) -> ManagerGeospatialContextResponse:
    return await service.geospatial_context(identity.user)


@router.get("/problems/top", response_model=DiagnosticResponse)
async def top_problems(
    identity: Annotated[AuthenticatedIdentity, Depends(current_manager)],
    service: Annotated[ProblemService, Depends(get_problem_service)],
) -> DiagnosticResponse:
    return await service.top(identity.user)


@router.get("/problems", response_model=DiagnosticResponse)
async def list_problems(
    identity: Annotated[AuthenticatedIdentity, Depends(current_manager)],
    service: Annotated[ProblemService, Depends(get_problem_service)],
    cursor: str | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
) -> DiagnosticResponse:
    return await service.list_ranked(identity.user, cursor=cursor, limit=limit)


@router.get("/problems/{problem_id}", response_model=ProblemDetailResponse)
async def problem_detail(
    problem_id: str,
    identity: Annotated[AuthenticatedIdentity, Depends(current_manager)],
    service: Annotated[ProblemService, Depends(get_problem_service)],
) -> ProblemDetailResponse:
    detail = await service.detail(identity.user, problem_id)
    return ProblemDetailResponse.model_validate(detail.model_dump(mode="python"))


@router.post("/prioritizations/{run_id}/selection", response_model=SelectionResponse)
async def select_problem(
    run_id: str,
    payload: SelectionRequest,
    request: Request,
    identity: Annotated[AuthenticatedIdentity, Depends(current_manager)],
    service: Annotated[ProblemService, Depends(get_problem_service)],
) -> SelectionResponse:
    selection = await service.select(
        identity.user,
        run_id,
        payload,
        request_id=request.state.request_id,
    )
    return SelectionResponse(selection=selection)
