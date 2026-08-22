"""Stable benchmark workflow errors."""

from app.core.errors import ApplicationError


class BenchmarkNotFoundError(ApplicationError):
    def __init__(self) -> None:
        super().__init__(
            code="BENCHMARK_NOT_FOUND",
            message="The benchmark case was not found in the authorized context.",
            status_code=404,
        )


class BenchmarkInvalidStateError(ApplicationError):
    def __init__(self) -> None:
        super().__init__(
            code="BENCHMARK_INVALID_STATE",
            message="The resource is not ready for this benchmark operation.",
            status_code=409,
        )


class BenchmarkConflictError(ApplicationError):
    def __init__(self) -> None:
        super().__init__(
            code="BENCHMARK_CONFLICT",
            message="A benchmark case already exists for this resolution.",
            status_code=409,
        )


class BenchmarkSimilarityUnavailableError(ApplicationError):
    def __init__(self) -> None:
        super().__init__(
            code="BENCHMARK_SIMILARITY_UNAVAILABLE",
            message="Benchmark similarity is temporarily unavailable.",
            status_code=503,
        )
