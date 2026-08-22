"""Responses API action-plan adapter tests using MockTransport only."""

import json
from decimal import Decimal

import httpx2
import pytest
from pydantic import ValidationError

from app.integrations.openai.action_plans import (
    ActionPlanModelContractError,
    OpenAiResponsesActionPlanModel,
)
from app.modules.action_plans.models import ActionPlanModelInput
from app.modules.ai.prompts import (
    ACTION_PLAN_INSTRUCTIONS,
    ACTION_PLAN_PROMPT_VERSION,
    ACTION_PLAN_REPAIR_INSTRUCTIONS,
    ACTION_PLAN_REPAIR_PROMPT_VERSION,
    ACTION_PLAN_SCHEMA_VERSION,
)
from app.modules.auth.models import Sector
from app.modules.problems.models import CriterionName, PriorityBand
from app.modules.questionnaires.models import (
    QuestionnaireAnswer,
    QuestionnaireContextSnapshot,
    QuestionnaireCriterionSnapshot,
    QuestionnaireOption,
    QuestionnaireQuestion,
)
from tests.action_plan_fakes import action_plan_output


def _input() -> ActionPlanModelInput:
    questions = [
        QuestionnaireQuestion(
            id=f"q{index}",
            text=f"Pergunta sintética {index}?",
            options=[
                QuestionnaireOption(id=f"q{index}_{suffix}", label=f"Alternativa {suffix}")
                for suffix in ("a", "b", "c")
            ],
        )
        for index in range(1, 6)
    ]
    return ActionPlanModelInput(
        action_plan_id="plan-synthetic",
        questionnaire_id="questionnaire-synthetic",
        problem_id="problem-synthetic",
        context=QuestionnaireContextSnapshot(
            prioritization_run_id="run-synthetic",
            prioritization_run_version="run-v1",
            prioritization_input_hash="a" * 64,
            rubric_version="rubric-v1",
            weights_version="weights-v1",
            priority_band_rules_version="bands-v1",
            problem_id="problem-synthetic",
            sector=Sector.ENVIRONMENT,
            jurisdiction_city="Cidade Sintética",
            jurisdiction_state="DF",
            axis_name="Governance",
            component_identifier="G1",
            item_identifier="A",
            description="Contexto público sintético.",
            maturity_status="SEM_PROGRESSO",
            rank=1,
            priority_score=Decimal("80"),
            priority_band=PriorityBand.RED,
            coverage=Decimal("1"),
            confidence=Decimal("0.75"),
            criteria=[
                QuestionnaireCriterionSnapshot(
                    criterion=criterion,
                    score=4,
                    explanation="Explicação sintética.",
                    source_ids=["source-synthetic"],
                    confidence=Decimal("0.75"),
                )
                for criterion in CriterionName
            ],
            source_id="source-synthetic",
            source_type="climate_assessment",
            source_version="2026-synthetic",
        ),
        questions=questions,
        answers=[
            QuestionnaireAnswer(question_id=question.id, option_id=question.options[0].id)
            for question in questions
        ],
    )


def _model(transport: httpx2.AsyncBaseTransport) -> OpenAiResponsesActionPlanModel:
    async def no_sleep(_delay: float) -> None:
        return None

    return OpenAiResponsesActionPlanModel(
        api_key="synthetic-test-key",
        base_url="https://api.openai.com/v1",
        model="gpt-5.6-terra",
        reasoning_effort="medium",
        timeout_seconds=1,
        max_attempts=1,
        max_output_tokens=4_000,
        circuit_failure_threshold=2,
        circuit_recovery_seconds=30,
        instructions=ACTION_PLAN_INSTRUCTIONS,
        repair_instructions=ACTION_PLAN_REPAIR_INSTRUCTIONS,
        prompt_version=ACTION_PLAN_PROMPT_VERSION,
        repair_prompt_version=ACTION_PLAN_REPAIR_PROMPT_VERSION,
        schema_version=ACTION_PLAN_SCHEMA_VERSION,
        transport=transport,
        sleep=no_sleep,
    )


async def test_action_plan_adapter_is_strict_stateless_and_has_no_tools() -> None:
    captured: dict[str, object] = {}
    payload = _input()

    def handler(request: httpx2.Request) -> httpx2.Response:
        captured.update(json.loads(request.content))
        return httpx2.Response(
            200,
            request=request,
            json={
                "id": "resp_action_plan_synthetic",
                "status": "completed",
                "output": [
                    {
                        "type": "message",
                        "content": [
                            {
                                "type": "output_text",
                                "text": action_plan_output(payload).model_dump_json(),
                            }
                        ],
                    }
                ],
                "usage": {"input_tokens": 200, "output_tokens": 180, "total_tokens": 380},
            },
        )

    result = await _model(httpx2.MockTransport(handler)).generate(
        payload,
        ai_run_id="ai-run-action-plan",
        repair=False,
    )

    assert len(result.output.steps) == 2
    assert captured["store"] is False
    assert "tools" not in captured
    assert captured["model"] == "gpt-5.6-terra"
    assert captured["metadata"]["purpose"] == "action_plan_generation"  # type: ignore[index]
    assert captured["text"]["format"]["strict"] is True  # type: ignore[index]


async def test_action_plan_adapter_marks_repair_and_rejects_invalid_output() -> None:
    captured: dict[str, object] = {}

    def handler(request: httpx2.Request) -> httpx2.Response:
        captured.update(json.loads(request.content))
        return httpx2.Response(
            200,
            request=request,
            json={
                "id": "resp_invalid",
                "status": "completed",
                "output": [{"type": "message", "content": [{"type": "output_text", "text": "{}"}]}],
            },
        )

    with pytest.raises(ActionPlanModelContractError):
        await _model(httpx2.MockTransport(handler)).generate(
            _input(),
            ai_run_id="ai-run-repair",
            repair=True,
        )

    assert captured["store"] is False
    assert captured["metadata"]["repair"] == "true"  # type: ignore[index]
    assert ACTION_PLAN_REPAIR_INSTRUCTIONS in str(captured["instructions"])


def test_action_plan_schema_rejects_forward_dependencies_and_mismatched_answers() -> None:
    payload = _input()
    output = action_plan_output(payload).model_dump(mode="python")
    output["steps"][0]["dependencies"] = ["step_2"]
    with pytest.raises(ValidationError, match="earlier steps"):
        type(action_plan_output(payload)).model_validate(output)

    invalid_input = payload.model_dump(mode="python")
    invalid_input["answers"][0]["option_id"] = "q1_not_available"
    with pytest.raises(ValidationError, match="available options"):
        ActionPlanModelInput.model_validate(invalid_input)
