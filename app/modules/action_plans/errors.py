"""Stable action-plan workflow errors."""

from app.core.errors import ApplicationError


class ActionPlanNotFoundError(ApplicationError):
    def __init__(self) -> None:
        super().__init__(
            code="ACTION_PLAN_NOT_FOUND",
            message="The action plan was not found in the authorized context.",
            status_code=404,
        )


class ActionPlanInvalidStateError(ApplicationError):
    def __init__(self) -> None:
        super().__init__(
            code="ACTION_PLAN_INVALID_STATE",
            message="The action plan is not in a valid state for this operation.",
            status_code=409,
        )


class ActionPlanStepNotFoundError(ApplicationError):
    def __init__(self) -> None:
        super().__init__(
            code="ACTION_PLAN_STEP_NOT_FOUND",
            message="The action-plan step was not found.",
            status_code=404,
        )


class ActionPlanGenerationUnavailableError(ApplicationError):
    def __init__(self) -> None:
        super().__init__(
            code="ACTION_PLAN_GENERATION_UNAVAILABLE",
            message="The action plan could not be generated safely.",
            status_code=503,
        )
