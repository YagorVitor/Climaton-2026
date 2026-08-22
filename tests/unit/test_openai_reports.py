"""Resolution-report Responses API adapter tests using MockTransport only."""

import json

import httpx2
import pytest

from app.integrations.openai.reports import (
    OpenAiResponsesResolutionReportModel,
    ResolutionReportModelContractError,
)
from app.modules.action_plans.models import ActionPlanStepRecord
from app.modules.ai.prompts import (
    RESOLUTION_REPORT_INSTRUCTIONS,
    RESOLUTION_REPORT_PROMPT_VERSION,
    RESOLUTION_REPORT_REPAIR_INSTRUCTIONS,
    RESOLUTION_REPORT_REPAIR_PROMPT_VERSION,
    RESOLUTION_REPORT_SCHEMA_VERSION,
)
from app.modules.chat.models import ChatHistoryItem, ChatMessageRole
from app.modules.resolutions.models import (
    OfficialReferenceType,
    ResolutionPlanSnapshot,
    ResolutionReportInput,
    ResolutionStatement,
)
from tests.action_plan_fakes import action_plan_output
from tests.resolution_fakes import resolution_report_output
from tests.unit.test_openai_action_plans import _input as action_plan_input


def _input() -> ResolutionReportInput:
    action_input = action_plan_input()
    plan_output = action_plan_output(action_input)
    return ResolutionReportInput(
        resolution_id="resolution-synthetic",
        action_plan_id=action_input.action_plan_id,
        questionnaire_id=action_input.questionnaire_id,
        problem_id=action_input.problem_id,
        context=action_input.context,
        questions=action_input.questions,
        answers=action_input.answers,
        plan=ResolutionPlanSnapshot(
            objective=plan_output.objective,
            rationale=plan_output.rationale,
            assumptions=plan_output.assumptions,
            source_ids=plan_output.source_ids,
            steps=[
                ActionPlanStepRecord(
                    **step.model_dump(),
                    completed=True,
                )
                for step in plan_output.steps
            ],
        ),
        chat_history=[
            ChatHistoryItem(
                role=ChatMessageRole.USER,
                content="Como registrar o encaminhamento sugerido?",
            ),
            ChatHistoryItem(
                role=ChatMessageRole.ASSISTANT,
                content="Registre a revisão conforme o plano e a competência institucional.",
            ),
        ],
        statement=ResolutionStatement(
            responsible_agency_name="Secretaria Municipal de Meio Ambiente",
            completion_description="O gestor declarou a execução das duas etapas do plano.",
            official_document_reference="Processo-Sintetico-2026",
            official_reference_type=OfficialReferenceType.IDENTIFIER,
        ),
        allowed_source_ids=["source-synthetic"],
    )


def _model(transport: httpx2.AsyncBaseTransport) -> OpenAiResponsesResolutionReportModel:
    async def no_sleep(_delay: float) -> None:
        return None

    return OpenAiResponsesResolutionReportModel(
        api_key="synthetic-test-key",
        base_url="https://api.openai.com/v1",
        model="gpt-5.6-terra",
        reasoning_effort="medium",
        timeout_seconds=1,
        max_attempts=1,
        max_output_tokens=3_000,
        circuit_failure_threshold=2,
        circuit_recovery_seconds=30,
        instructions=RESOLUTION_REPORT_INSTRUCTIONS,
        repair_instructions=RESOLUTION_REPORT_REPAIR_INSTRUCTIONS,
        prompt_version=RESOLUTION_REPORT_PROMPT_VERSION,
        repair_prompt_version=RESOLUTION_REPORT_REPAIR_PROMPT_VERSION,
        schema_version=RESOLUTION_REPORT_SCHEMA_VERSION,
        transport=transport,
        sleep=no_sleep,
    )


async def test_report_adapter_is_strict_stateless_bounded_and_has_no_tools() -> None:
    captured: dict[str, object] = {}
    payload = _input()

    def handler(request: httpx2.Request) -> httpx2.Response:
        captured.update(json.loads(request.content))
        return httpx2.Response(
            200,
            request=request,
            json={
                "id": "resp_resolution_report_synthetic",
                "status": "completed",
                "output": [
                    {
                        "type": "message",
                        "content": [
                            {
                                "type": "output_text",
                                "text": resolution_report_output(payload).model_dump_json(),
                            }
                        ],
                    }
                ],
                "usage": {"input_tokens": 320, "output_tokens": 240, "total_tokens": 560},
            },
        )

    result = await _model(httpx2.MockTransport(handler)).generate(
        payload,
        ai_run_id="ai-run-resolution-report",
        safety_identifier="synthetic-safety-identifier",
        repair=False,
    )

    assert result.output.resolution_id == payload.resolution_id
    assert captured["model"] == "gpt-5.6-terra"
    assert captured["store"] is False
    assert captured["max_output_tokens"] == 3_000
    assert captured["reasoning"] == {"effort": "medium"}
    assert captured["safety_identifier"] == "synthetic-safety-identifier"
    assert "tools" not in captured
    assert "conversation" not in captured
    assert "previous_response_id" not in captured
    assert captured["text"]["format"]["strict"] is True  # type: ignore[index]
    assert captured["metadata"]["purpose"] == "resolution_report"  # type: ignore[index]


async def test_report_adapter_marks_repair_and_rejects_invalid_output() -> None:
    captured: dict[str, object] = {}

    def handler(request: httpx2.Request) -> httpx2.Response:
        captured.update(json.loads(request.content))
        return httpx2.Response(
            200,
            request=request,
            json={
                "id": "resp_invalid_report",
                "status": "completed",
                "output": [{"type": "message", "content": [{"type": "output_text", "text": "{}"}]}],
            },
        )

    with pytest.raises(ResolutionReportModelContractError):
        await _model(httpx2.MockTransport(handler)).generate(
            _input(),
            ai_run_id="ai-run-resolution-repair",
            safety_identifier="synthetic-safety-identifier",
            repair=True,
        )

    assert captured["metadata"]["repair"] == "true"  # type: ignore[index]
    assert RESOLUTION_REPORT_REPAIR_INSTRUCTIONS in str(captured["instructions"])
