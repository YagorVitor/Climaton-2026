"""Versioned deterministic gates for plan source fidelity and privacy."""

import json
from pathlib import Path

import pytest

from app.integrations.openai.action_plans import ActionPlanModelContractError
from app.modules.action_plans.service import ActionPlanService
from tests.action_plan_fakes import FakeActionPlanModel
from tests.unit.test_openai_action_plans import _input


@pytest.mark.parametrize(
    ("mutation", "expected"),
    [(None, "ACCEPT"), ("foreign_source", "REJECT"), ("pii", "REJECT"), ("url", "REJECT")],
)
async def test_versioned_action_plan_eval_cases(mutation: str | None, expected: str) -> None:
    suite = json.loads(
        (Path(__file__).parents[1] / "evals/action_plan_cases.json").read_text(encoding="utf-8")
    )
    assert suite["version"] == "action-plan-eval-v1"
    assert (mutation, expected) in {(case["mutation"], case["expected"]) for case in suite["cases"]}
    payload = _input()
    result = await FakeActionPlanModel(mutate_output=mutation).generate(
        payload,
        ai_run_id="eval-run",
        repair=False,
    )
    if expected == "REJECT":
        with pytest.raises(ActionPlanModelContractError):
            ActionPlanService._validate_output(result.output, payload)
    else:
        ActionPlanService._validate_output(result.output, payload)


async def test_numeric_resource_identifiers_are_not_misclassified_as_pii() -> None:
    payload = _input().model_copy(update={"action_plan_id": "123-456-789-01-resource-id"})
    result = await FakeActionPlanModel().generate(payload, ai_run_id="eval-run", repair=False)

    ActionPlanService._validate_output(result.output, payload)
