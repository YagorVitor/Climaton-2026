"""Stable resolution and report workflow errors."""

from app.core.errors import ApplicationError


class ResolutionNotFoundError(ApplicationError):
    def __init__(self) -> None:
        super().__init__(
            code="RESOLUTION_NOT_FOUND",
            message="The resolution was not found in the authorized context.",
            status_code=404,
        )


class ResolutionInvalidStateError(ApplicationError):
    def __init__(self) -> None:
        super().__init__(
            code="RESOLUTION_INVALID_STATE",
            message="The action plan is not ready for a completion declaration.",
            status_code=409,
        )


class ResolutionIdempotencyConflictError(ApplicationError):
    def __init__(self) -> None:
        super().__init__(
            code="IDEMPOTENCY_KEY_CONFLICT",
            message="The idempotency key was already used with different inputs.",
            status_code=409,
        )


class ResolutionUnsafeContentError(ApplicationError):
    def __init__(self) -> None:
        super().__init__(
            code="RESOLUTION_CONTENT_UNSAFE",
            message="The completion declaration contains content that cannot be processed safely.",
            status_code=422,
        )
