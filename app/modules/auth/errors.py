"""Stable public errors for identity flows."""

from app.core.errors import ApplicationError


class RegistrationUnavailableError(ApplicationError):
    def __init__(self) -> None:
        super().__init__(
            code="REGISTRATION_UNAVAILABLE",
            message="The registration could not be completed.",
            status_code=409,
        )


class InvalidCredentialsError(ApplicationError):
    def __init__(self) -> None:
        super().__init__(
            code="INVALID_CREDENTIALS",
            message="The credentials are invalid.",
            status_code=401,
        )


class InvalidSessionError(ApplicationError):
    def __init__(self) -> None:
        super().__init__(
            code="INVALID_SESSION",
            message="The session is invalid or expired.",
            status_code=401,
        )


class AuthRateLimitedError(ApplicationError):
    def __init__(self) -> None:
        super().__init__(
            code="AUTH_RATE_LIMITED",
            message="Too many authentication attempts. Try again later.",
            status_code=429,
        )


class ForbiddenError(ApplicationError):
    def __init__(self) -> None:
        super().__init__(
            code="FORBIDDEN",
            message="The authenticated user cannot perform this operation.",
            status_code=403,
        )


class CepNotFoundApplicationError(ApplicationError):
    def __init__(self) -> None:
        super().__init__(
            code="CEP_NOT_FOUND",
            message="The institutional CEP was not found.",
            status_code=422,
        )


class CepUnavailableApplicationError(ApplicationError):
    def __init__(self) -> None:
        super().__init__(
            code="CEP_SERVICE_UNAVAILABLE",
            message="The CEP service is temporarily unavailable.",
            status_code=503,
        )


class UserNotFoundError(ApplicationError):
    def __init__(self) -> None:
        super().__init__(code="USER_NOT_FOUND", message="The user was not found.", status_code=404)
