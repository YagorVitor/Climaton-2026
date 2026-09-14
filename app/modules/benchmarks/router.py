"""Consent, review, manager-modal, and public purple-point routes."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from app.modules.auth.dependencies import AuthenticatedIdentity, current_admin, current_manager
from app.modules.benchmarks.dependencies import get_benchmark_service
from app.modules.benchmarks.models import BenchmarkStatus
from app.modules.benchmarks.schemas import (
    BenchmarkCaseResponse,
    BenchmarkManagerItem,
    BenchmarkManagerListResponse,
    BenchmarkPublicListResponse,
    BenchmarkPublicPoint,
    BenchmarkReviewDetail,
    BenchmarkReviewListResponse,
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
            identity.user,
            case_id,
            decision=payload.decision,
            comment=payload.review_comment,
            public_summary=payload.public_summary,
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
                case_title=match.case_title or match.case.public_summary,
                case_summary=match.case_summary or match.explanation,
                similarity_ai_run_id=match.ai_run_id,
                position=match.position,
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


@router.get("/review/benchmark-cases", response_model=BenchmarkReviewListResponse)
async def list_benchmarks_for_review(
    identity: Annotated[AuthenticatedIdentity, Depends(current_admin)],
    service: Annotated[BenchmarkService, Depends(get_benchmark_service)],
    status: BenchmarkStatus = BenchmarkStatus.PENDING_REVIEW,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0, le=100_000)] = 0,
) -> BenchmarkReviewListResponse:
    return await service.list_for_review(status=status, limit=limit, offset=offset)


@router.get("/review/benchmark-cases/{case_id}", response_model=BenchmarkReviewDetail)
async def benchmark_review_detail(
    case_id: str,
    identity: Annotated[AuthenticatedIdentity, Depends(current_admin)],
    service: Annotated[BenchmarkService, Depends(get_benchmark_service)],
) -> BenchmarkReviewDetail:
    return await service.review_detail(case_id)
