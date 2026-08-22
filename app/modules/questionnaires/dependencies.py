"""Questionnaire-service dependency for authenticated manager routes."""

from fastapi import Request

from app.core.errors import ServiceUnavailableError
from app.modules.questionnaires.service import QuestionnaireService


async def get_questionnaire_service(request: Request) -> QuestionnaireService:
    service = getattr(request.app.state, "questionnaire_service", None)
    if not isinstance(service, QuestionnaireService):
        raise ServiceUnavailableError
    return service
