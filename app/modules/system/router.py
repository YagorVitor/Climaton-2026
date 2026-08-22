"""Liveness and readiness endpoints."""

import logging
from typing import Literal

from fastapi import APIRouter, Request, status
from pydantic import BaseModel

from app.core.errors import ErrorEnvelope, ServiceUnavailableError
from app.db.mongodb import DatabaseManager

logger = logging.getLogger(__name__)
router = APIRouter()


class HealthResponse(BaseModel):
    status: Literal["ok"] = "ok"


class ReadinessResponse(BaseModel):
    status: Literal["ready"] = "ready"


@router.get("/health", response_model=HealthResponse, summary="Process liveness")
async def health() -> HealthResponse:
    """Report process liveness without touching external dependencies."""

    return HealthResponse()


@router.get(
    "/ready",
    response_model=ReadinessResponse,
    responses={status.HTTP_503_SERVICE_UNAVAILABLE: {"model": ErrorEnvelope}},
    summary="Dependency readiness",
)
async def ready(request: Request) -> ReadinessResponse:
    """Report readiness only when essential dependencies respond."""

    database: DatabaseManager = request.app.state.database
    try:
        await database.ping()
    except Exception as exc:
        logger.warning(
            "mongodb readiness check failed",
            extra={"error_type": type(exc).__name__},
        )
        raise ServiceUnavailableError from exc
    return ReadinessResponse()
