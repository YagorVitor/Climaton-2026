"""Responses API scoped-chat adapter tests using MockTransport only."""

import json

import httpx2
import pytest

from app.integrations.openai.chat import ChatModelContractError, OpenAiResponsesChatModel
from app.modules.action_plans.models import ActionPlanState, ActionPlanStepRecord
from app.modules.ai.prompts import CHAT_INSTRUCTIONS, CHAT_PROMPT_VERSION, CHAT_SCHEMA_VERSION
from app.modules.chat.models import (
    ChatHistoryItem,
    ChatMessageRole,
    ChatModelInput,
    ChatPlanSnapshot,
)
from tests.action_plan_fakes import action_plan_output
from tests.chat_fakes import chat_output
from tests.unit.test_openai_action_plans import _input as action_plan_input


def _input() -> ChatModelInput:
    base = action_plan_input()
    plan = action_plan_output(base)
    return ChatModelInput(
        session_id="session-synthetic",
        action_plan_id=base.action_plan_id,
        problem_id=base.problem_id,
        context=base.context,
        questions=base.questions,
        answers=base.answers,
        plan=ChatPlanSnapshot(
            state=ActionPlanState.IN_PROGRESS,
            objective=plan.objective,
            rationale=plan.rationale,
            assumptions=plan.assumptions,
            source_ids=plan.source_ids,
            steps=[ActionPlanStepRecord(**step.model_dump()) for step in plan.steps],
            completed_steps=0,
            total_steps=len(plan.steps),
        ),
        history=[
            ChatHistoryItem(role=ChatMessageRole.USER, content="Dúvida sintética anterior."),
            ChatHistoryItem(role=ChatMessageRole.ASSISTANT, content="Resposta sintética anterior."),
        ],
        user_message="Como devo interpretar a primeira etapa?",
        allowed_source_ids=[base.context.source_id],
    )


def _model(transport: httpx2.AsyncBaseTransport) -> OpenAiResponsesChatModel:
    async def no_sleep(_delay: float) -> None:
        return None

    return OpenAiResponsesChatModel(
        api_key="synthetic-test-key",
        base_url="https://api.openai.com/v1",
        model="gpt-5.6-luna",
        reasoning_effort="low",
        timeout_seconds=1,
        max_attempts=1,
        max_output_tokens=800,
        circuit_failure_threshold=2,
        circuit_recovery_seconds=30,
        instructions=CHAT_INSTRUCTIONS,
        prompt_version=CHAT_PROMPT_VERSION,
        schema_version=CHAT_SCHEMA_VERSION,
        transport=transport,
        sleep=no_sleep,
    )


async def test_chat_adapter_is_stateless_strict_and_has_no_tools() -> None:
    captured: dict[str, object] = {}
    payload = _input()

    def handler(request: httpx2.Request) -> httpx2.Response:
        captured.update(json.loads(request.content))
        return httpx2.Response(
            200,
            request=request,
            json={
                "id": "resp_chat_synthetic",
                "status": "completed",
                "output": [
                    {
                        "type": "message",
                        "content": [
                            {
                                "type": "output_text",
                                "text": chat_output(payload).model_dump_json(),
                            }
                        ],
                    }
                ],
                "usage": {"input_tokens": 160, "output_tokens": 60, "total_tokens": 220},
            },
        )

    result = await _model(httpx2.MockTransport(handler)).respond(
        payload,
        ai_run_id="ai-run-chat",
        safety_identifier="hashed-manager-identifier",
    )

    assert result.output.scope_status == "IN_SCOPE"
    assert captured["model"] == "gpt-5.6-luna"
    assert captured["store"] is False
    assert captured["safety_identifier"] == "hashed-manager-identifier"
    assert captured["max_output_tokens"] == 800
    assert captured["reasoning"] == {"effort": "low"}
    assert "tools" not in captured
    assert "previous_response_id" not in captured
    assert "conversation" not in captured
    assert captured["text"]["format"]["strict"] is True  # type: ignore[index]


async def test_chat_adapter_rejects_invalid_structured_output() -> None:
    def handler(request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(
            200,
            request=request,
            json={
                "id": "resp_chat_invalid",
                "status": "completed",
                "output": [{"type": "message", "content": [{"type": "output_text", "text": "{}"}]}],
            },
        )

    with pytest.raises(ChatModelContractError):
        await _model(httpx2.MockTransport(handler)).respond(
            _input(),
            ai_run_id="ai-run-chat-invalid",
            safety_identifier="hashed-manager-identifier",
        )
