"""Deterministic questionnaire repository and model doubles."""

from datetime import datetime
from uuid import uuid4

from app.integrations.openai.questionnaires import (
    QuestionnaireModelContractError,
    QuestionnaireModelResult,
)
from app.integrations.openai.responses import ModelUsage
from app.modules.questionnaires.errors import (
    QuestionnaireIdempotencyConflictError,
    QuestionnaireInvalidStateError,
)
from app.modules.questionnaires.models import (
    QuestionnaireAnswer,
    QuestionnaireContextSnapshot,
    QuestionnaireModelInput,
    QuestionnaireModelOutput,
    QuestionnaireOption,
    QuestionnaireQuestion,
    QuestionnaireRecord,
    QuestionnaireReservation,
    QuestionnaireStatus,
)


def questionnaire_output(payload: QuestionnaireModelInput) -> QuestionnaireModelOutput:
    return QuestionnaireModelOutput(
        questionnaire_id=payload.questionnaire_id,
        problem_id=payload.context.problem_id,
        questions=[
            QuestionnaireQuestion(
                id=f"q{index}",
                text=f"Pergunta sintética {index}?",
                options=[
                    QuestionnaireOption(
                        id=f"q{index}_{suffix}",
                        label=f"Alternativa sintética {suffix.upper()} da pergunta {index}",
                    )
                    for suffix in ("a", "b", "c")
                ],
            )
            for index in range(1, 6)
        ],
    )


class FakeQuestionnaireModel:
    def __init__(self, *, contract_failures: int = 0) -> None:
        self.contract_failures = contract_failures
        self.calls: list[bool] = []

    async def generate(
        self,
        payload: QuestionnaireModelInput,
        *,
        ai_run_id: str,
        repair: bool,
    ) -> QuestionnaireModelResult:
        self.calls.append(repair)
        if len(self.calls) <= self.contract_failures:
            raise QuestionnaireModelContractError("Synthetic invalid contract")
        return QuestionnaireModelResult(
            response_id=f"response-{ai_run_id}",
            output=questionnaire_output(payload),
            usage=ModelUsage(input_tokens=120, output_tokens=80, total_tokens=200),
            latency_ms=20,
        )


class InMemoryQuestionnaireRepository:
    def __init__(self) -> None:
        self.questionnaires: dict[str, QuestionnaireRecord] = {}

    async def ensure_ready(self) -> None:
        return None

    async def reserve(
        self,
        *,
        manager_id: str,
        problem_id: str,
        prioritization_run_id: str,
        context_hash: str,
        idempotency_key_hash: str,
        context: QuestionnaireContextSnapshot,
        model: str,
        prompt_version: str,
        schema_version: str,
        created_at: datetime,
    ) -> QuestionnaireReservation:
        for record in self.questionnaires.values():
            same_key = (
                record.manager_id == manager_id
                and record.idempotency_key_hash == idempotency_key_hash
            )
            same_context = (
                record.manager_id == manager_id
                and record.problem_id == problem_id
                and record.prioritization_run_id == prioritization_run_id
                and record.context_hash == context_hash
            )
            if same_key or same_context:
                if (
                    record.context_hash != context_hash
                    or record.idempotency_key_hash != idempotency_key_hash
                ):
                    raise QuestionnaireIdempotencyConflictError
                return QuestionnaireReservation(questionnaire=record, created=False)
        identifier = str(uuid4())
        record = QuestionnaireRecord(
            id=identifier,
            manager_id=manager_id,
            problem_id=problem_id,
            prioritization_run_id=prioritization_run_id,
            context_hash=context_hash,
            idempotency_key_hash=idempotency_key_hash,
            context=context,
            status=QuestionnaireStatus.GENERATING,
            model=model,
            prompt_version=prompt_version,
            schema_version=schema_version,
            created_at=created_at,
            updated_at=created_at,
        )
        self.questionnaires[identifier] = record
        return QuestionnaireReservation(questionnaire=record, created=True)

    async def mark_ready(
        self,
        questionnaire_id: str,
        *,
        output: QuestionnaireModelOutput,
        ai_run_ids: list[str],
        updated_at: datetime,
    ) -> QuestionnaireRecord:
        current = self.questionnaires[questionnaire_id]
        if current.status is not QuestionnaireStatus.GENERATING:
            raise QuestionnaireInvalidStateError
        updated = current.model_copy(
            update={
                "status": QuestionnaireStatus.READY,
                "questions": output.questions,
                "ai_run_ids": ai_run_ids,
                "generation_attempts": len(ai_run_ids),
                "updated_at": updated_at,
                "error_code": None,
            }
        )
        self.questionnaires[questionnaire_id] = updated
        return updated

    async def mark_failed(
        self,
        questionnaire_id: str,
        *,
        ai_run_ids: list[str],
        error_code: str,
        updated_at: datetime,
    ) -> QuestionnaireRecord:
        current = self.questionnaires[questionnaire_id]
        updated = current.model_copy(
            update={
                "status": QuestionnaireStatus.FAILED,
                "ai_run_ids": ai_run_ids,
                "generation_attempts": len(ai_run_ids),
                "error_code": error_code,
                "updated_at": updated_at,
            }
        )
        self.questionnaires[questionnaire_id] = updated
        return updated

    async def get(self, questionnaire_id: str) -> QuestionnaireRecord | None:
        return self.questionnaires.get(questionnaire_id)

    async def submit_answers(
        self,
        questionnaire_id: str,
        *,
        answers: list[QuestionnaireAnswer],
        answers_hash: str,
        idempotency_key_hash: str,
        answered_at: datetime,
    ) -> QuestionnaireRecord:
        current = self.questionnaires[questionnaire_id]
        if current.status is QuestionnaireStatus.ANSWERED:
            if (
                current.answers_hash != answers_hash
                or current.answer_idempotency_key_hash != idempotency_key_hash
            ):
                raise QuestionnaireIdempotencyConflictError
            return current
        if current.status is not QuestionnaireStatus.READY:
            raise QuestionnaireInvalidStateError
        updated = current.model_copy(
            update={
                "status": QuestionnaireStatus.ANSWERED,
                "answers": answers,
                "answers_hash": answers_hash,
                "answer_idempotency_key_hash": idempotency_key_hash,
                "answered_at": answered_at,
                "updated_at": answered_at,
            }
        )
        self.questionnaires[questionnaire_id] = updated
        return updated

    async def link_action_plan(
        self,
        questionnaire_id: str,
        *,
        action_plan_id: str,
        updated_at: datetime,
    ) -> QuestionnaireRecord:
        current = self.questionnaires[questionnaire_id]
        if current.action_plan_id not in {None, action_plan_id}:
            raise QuestionnaireInvalidStateError
        updated = current.model_copy(
            update={"action_plan_id": action_plan_id, "updated_at": updated_at}
        )
        self.questionnaires[questionnaire_id] = updated
        return updated
