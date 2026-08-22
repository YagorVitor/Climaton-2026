"""Consent, review, manager-modal, and public purple-point routes."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from app.modules.auth.dependencies import AuthenticatedIdentity, current_admin, current_manager
from app.modules.benchmarks.dependencies import get_benchmark_service
from app.modules.benchmarks.schemas import (
    BenchmarkCaseResponse,
    BenchmarkManagerItem,
    BenchmarkManagerListResponse,
    BenchmarkPublicListResponse,
    BenchmarkPublicPoint,
    BenchmarkReviewRequest,
    BenchmarkSubmissionRequest,
)
from app.modules.benchmarks.service import BenchmarkService

router = APIRouter()


@router.post(
    "/manager/resolutions/{resolution_id}/benchmark",
    response_model=BenchmarkCaseResponse,
    status_code=status.HTTP_201_CREATED,
)
async def submit_benchmark(
    resolution_id: str,
    payload: BenchmarkSubmissionRequest,
    identity: Annotated[AuthenticatedIdentity, Depends(current_manager)],
    service: Annotated[BenchmarkService, Depends(get_benchmark_service)],
) -> BenchmarkCaseResponse:
    return BenchmarkCaseResponse.from_record(
        await service.submit(identity.user, resolution_id, payload)
    )


@router.post("/review/benchmark-cases/{case_id}/decision", response_model=BenchmarkCaseResponse)
async def review_benchmark(
    case_id: str,
    payload: BenchmarkReviewRequest,
    identity: Annotated[AuthenticatedIdentity, Depends(current_admin)],
    service: Annotated[BenchmarkService, Depends(get_benchmark_service)],
) -> BenchmarkCaseResponse:
    return BenchmarkCaseResponse.from_record(
        await service.review(
            identity.user, case_id, decision=payload.decision, comment=payload.review_comment
        )
    )


@router.get(
    "/manager/problems/{problem_id}/benchmarks", response_model=BenchmarkManagerListResponse
)
async def manager_benchmarks(
    problem_id: str,
    identity: Annotated[AuthenticatedIdentity, Depends(current_manager)],
    service: Annotated[BenchmarkService, Depends(get_benchmark_service)],
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
) -> BenchmarkManagerListResponse:
    cases = await service.similar_for_manager(identity.user, problem_id, limit=limit)
    return BenchmarkManagerListResponse(
        items=[
            BenchmarkManagerItem(
                **match.case.model_dump(
                    include=set(BenchmarkManagerItem.model_fields)
                    - {
                        "similarity_confidence",
                        "similarity_explanation",
                        "similarity_ai_run_id",
                    }
                ),
                similarity_confidence=match.confidence,
                similarity_explanation=match.explanation,
                similarity_ai_run_id=match.ai_run_id,
            )
            for match in cases
        ]
    )


@router.get("/public/benchmarks", response_model=BenchmarkPublicListResponse)
async def public_benchmarks(
    service: Annotated[BenchmarkService, Depends(get_benchmark_service)],
    limit: Annotated[int, Query(ge=1, le=200)] = 100,
) -> BenchmarkPublicListResponse:
    cases = await service.public_points(limit=limit)
    return BenchmarkPublicListResponse(
        items=[
            BenchmarkPublicPoint(
                **point.case.model_dump(include=set(BenchmarkPublicPoint.model_fields)),
                position=point.position,
            )
            for point in cases
        ]
    )
