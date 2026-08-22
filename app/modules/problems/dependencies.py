"""Problem-service dependency for authenticated manager routes."""

from fastapi import Request

from app.core.errors import ServiceUnavailableError
from app.modules.problems.service import ProblemService


async def get_problem_service(request: Request) -> ProblemService:
    service = getattr(request.app.state, "problem_service", None)
    if not isinstance(service, ProblemService):
        raise ServiceUnavailableError
    return service
