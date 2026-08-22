"""Stable scoped-chat workflow errors."""

from app.core.errors import ApplicationError


class ChatNotFoundError(ApplicationError):
    def __init__(self) -> None:
        super().__init__(
            code="CHAT_NOT_FOUND",
            message="The chat was not found in the authorized context.",
            status_code=404,
        )


class ChatClosedError(ApplicationError):
    def __init__(self) -> None:
        super().__init__(
            code="CHAT_CLOSED",
            message="The chat is closed for this action plan.",
            status_code=409,
        )


class ChatLimitExceededError(ApplicationError):
    def __init__(self) -> None:
        super().__init__(
            code="CHAT_LIMIT_EXCEEDED",
            message="The chat turn limit has been reached.",
            status_code=429,
        )


class ChatMessageUnsafeError(ApplicationError):
    def __init__(self) -> None:
        super().__init__(
            code="CHAT_MESSAGE_UNSAFE",
            message="The message cannot be processed safely.",
            status_code=422,
        )


class ChatIdempotencyConflictError(ApplicationError):
    def __init__(self) -> None:
        super().__init__(
            code="IDEMPOTENCY_KEY_CONFLICT",
            message="The idempotency key was already used with different inputs.",
            status_code=409,
        )


class ChatResponseInProgressError(ApplicationError):
    def __init__(self) -> None:
        super().__init__(
            code="CHAT_RESPONSE_IN_PROGRESS",
            message="A response for this message is already in progress.",
            status_code=409,
        )


class ChatResponseUnavailableError(ApplicationError):
    def __init__(self) -> None:
        super().__init__(
            code="CHAT_RESPONSE_UNAVAILABLE",
            message="The chat response could not be generated safely.",
            status_code=503,
        )
