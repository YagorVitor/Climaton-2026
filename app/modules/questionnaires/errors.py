"""Stable questionnaire workflow errors."""

from app.core.errors import ApplicationError


class QuestionnaireNotFoundError(ApplicationError):
    def __init__(self) -> None:
        super().__init__(
            code="QUESTIONNAIRE_NOT_FOUND",
            message="The questionnaire was not found in the authorized context.",
            status_code=404,
        )


class QuestionnaireInProgressError(ApplicationError):
    def __init__(self) -> None:
        super().__init__(
            code="QUESTIONNAIRE_GENERATION_IN_PROGRESS",
            message="Questionnaire generation is already in progress.",
            status_code=409,
        )


class QuestionnaireInvalidStateError(ApplicationError):
    def __init__(self) -> None:
        super().__init__(
            code="QUESTIONNAIRE_INVALID_STATE",
            message="The questionnaire is not ready for this operation.",
            status_code=409,
        )


class QuestionnaireIdempotencyConflictError(ApplicationError):
    def __init__(self) -> None:
        super().__init__(
            code="IDEMPOTENCY_KEY_CONFLICT",
            message="The idempotency key was already used with different inputs.",
            status_code=409,
        )


class QuestionnaireAnswerInvalidError(ApplicationError):
    def __init__(self) -> None:
        super().__init__(
            code="QUESTIONNAIRE_ANSWER_INVALID",
            message="Every question must reference one of its available options.",
            status_code=422,
        )


class QuestionnaireUnsafeContextError(ApplicationError):
    def __init__(self) -> None:
        super().__init__(
            code="QUESTIONNAIRE_CONTEXT_UNSAFE",
            message="The authorized context requires review before AI processing.",
            status_code=409,
        )


class QuestionnaireGenerationUnavailableError(ApplicationError):
    def __init__(self) -> None:
        super().__init__(
            code="QUESTIONNAIRE_GENERATION_UNAVAILABLE",
            message="The questionnaire could not be generated safely.",
            status_code=503,
        )
