from fastapi import Request

from app.core.errors import ServiceUnavailableError
from app.modules.benchmarks.service import BenchmarkService


async def get_benchmark_service(request: Request) -> BenchmarkService:
    service = getattr(request.app.state, "benchmark_service", None)
    if not isinstance(service, BenchmarkService):
        raise ServiceUnavailableError
    return service
