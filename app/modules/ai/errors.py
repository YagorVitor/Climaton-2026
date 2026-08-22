"""Safe internal AI orchestration errors."""


class AiOrchestrationError(Exception):
    """Base AI orchestration failure without sensitive provider details."""


class AiRunExhaustedError(AiOrchestrationError):
    """The configured attempt limit was reached."""


class AiOutputGuardrailError(AiOrchestrationError):
    """The structured output violated authorization or traceability rules."""
