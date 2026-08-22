"""Stable problem-diagnostic errors."""

from app.core.errors import ApplicationError


class DataImportNotFoundError(ApplicationError):
    def __init__(self) -> None:
        super().__init__(
            code="DATA_IMPORT_NOT_FOUND",
            message="The completed climate-data import was not found.",
            status_code=404,
        )


class EntityNotFoundError(ApplicationError):
    def __init__(self) -> None:
        super().__init__(
            code="CLIMATE_ENTITY_NOT_FOUND",
            message="The climate entity was not found in the selected import.",
            status_code=404,
        )


class DiagnosticNotFoundError(ApplicationError):
    def __init__(self) -> None:
        super().__init__(
            code="DIAGNOSTIC_NOT_FOUND",
            message="No diagnostic is configured for this jurisdiction and sector.",
            status_code=404,
        )


class ProblemNotFoundError(ApplicationError):
    def __init__(self) -> None:
        super().__init__(
            code="PROBLEM_NOT_FOUND",
            message="The problem was not found in the authorized ranking.",
            status_code=404,
        )


class InvalidDiagnosticStateError(ApplicationError):
    def __init__(self) -> None:
        super().__init__(
            code="DIAGNOSTIC_NOT_READY",
            message="The diagnostic is not ready for this operation.",
            status_code=409,
        )


class ProblemSelectionRequiredError(ApplicationError):
    def __init__(self) -> None:
        super().__init__(
            code="PROBLEM_SELECTION_REQUIRED",
            message="Select this problem before requesting a questionnaire.",
            status_code=409,
        )


class JurisdictionNotConfirmedError(ApplicationError):
    def __init__(self) -> None:
        super().__init__(
            code="JURISDICTION_NOT_CONFIRMED",
            message="Confirm the institutional jurisdiction before accessing the diagnostic.",
            status_code=409,
        )


class InvalidCursorError(ApplicationError):
    def __init__(self) -> None:
        super().__init__(code="INVALID_CURSOR", message="The cursor is invalid.", status_code=422)


class PrioritizationInputError(ValueError):
    """Internal criteria reference a candidate outside the materialization."""
