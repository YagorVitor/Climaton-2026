"""Resolution service dependency for authenticated manager routes."""

from fastapi import Request

from app.core.errors import ServiceUnavailableError
from app.modules.resolutions.service import ResolutionService


async def get_resolution_service(request: Request) -> ResolutionService:
    service = getattr(request.app.state, "resolution_service", None)
    if not isinstance(service, ResolutionService):
        raise ServiceUnavailableError
    return service
