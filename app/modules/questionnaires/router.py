"""Authenticated questionnaire generation and deterministic answer endpoints."""

from typing import Annotated

from fastapi import APIRouter, Depends, Header

from app.modules.auth.dependencies import AuthenticatedIdentity, current_manager
from app.modules.questionnaires.dependencies import get_questionnaire_service
from app.modules.questionnaires.schemas import (
    QuestionnaireResponse,
    SubmitQuestionnaireAnswersRequest,
)
from app.modules.questionnaires.service import QuestionnaireService

router = APIRouter(prefix="/manager")

IdempotencyKey = Annotated[
    str,
    Header(
        alias="Idempotency-Key",
        min_length=16,
        max_length=128,
        pattern=r"^[A-Za-z0-9._:-]+$",
    ),
]


@router.post(
    "/problems/{problem_id}/questionnaire",
    response_model=QuestionnaireResponse,
)
async def create_questionnaire(
    problem_id: str,
    idempotency_key: IdempotencyKey,
    identity: Annotated[AuthenticatedIdentity, Depends(current_manager)],
    service: Annotated[QuestionnaireService, Depends(get_questionnaire_service)],
) -> QuestionnaireResponse:
    questionnaire = await service.create(
        identity.user,
        problem_id,
        idempotency_key=idempotency_key,
    )
    return QuestionnaireResponse.from_record(questionnaire)


@router.post(
    "/questionnaires/{questionnaire_id}/answers",
    response_model=QuestionnaireResponse,
)
async def submit_questionnaire_answers(
    questionnaire_id: str,
    payload: SubmitQuestionnaireAnswersRequest,
    idempotency_key: IdempotencyKey,
    identity: Annotated[AuthenticatedIdentity, Depends(current_manager)],
    service: Annotated[QuestionnaireService, Depends(get_questionnaire_service)],
) -> QuestionnaireResponse:
    questionnaire = await service.submit_answers(
        identity.user,
        questionnaire_id,
        payload,
        idempotency_key=idempotency_key,
    )
    return QuestionnaireResponse.from_record(questionnaire)
