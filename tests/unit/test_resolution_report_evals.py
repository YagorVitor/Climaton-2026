"""Versioned deterministic gates for private report identity, sources, and privacy."""

import json
from pathlib import Path

import pytest

from app.integrations.openai.reports import ResolutionReportModelContractError
from app.modules.resolutions.service import ResolutionService
from tests.resolution_fakes import FakeResolutionReportModel
from tests.unit.test_openai_reports import _input


@pytest.mark.parametrize(
    ("mutation", "expected"),
    [
        (None, "ACCEPT"),
        ("foreign_source", "REJECT"),
        ("wrong_identity", "REJECT"),
        ("pii", "REJECT"),
    ],
)
async def test_versioned_resolution_report_eval_cases(
    mutation: str | None,
    expected: str,
) -> None:
    suite = json.loads(
        (Path(__file__).parents[1] / "evals/resolution_report_cases.json").read_text(
            encoding="utf-8"
        )
    )
    assert suite["version"] == "resolution-report-eval-v1"
    assert (mutation, expected) in {(case["mutation"], case["expected"]) for case in suite["cases"]}
    payload = _input()
    result = await FakeResolutionReportModel(mutation=mutation).generate(
        payload,
        ai_run_id="eval-run",
        safety_identifier="eval-safety",
        repair=False,
    )
    if expected == "REJECT":
        with pytest.raises(ResolutionReportModelContractError):
            ResolutionService._validate_output(result.output, payload)
    else:
        ResolutionService._validate_output(result.output, payload)


async def test_numeric_resolution_identifier_is_not_misclassified_as_pii() -> None:
    payload = _input().model_copy(update={"resolution_id": "123-456-789-01-resource-id"})
    result = await FakeResolutionReportModel().generate(
        payload,
        ai_run_id="eval-run",
        safety_identifier="eval-safety",
        repair=False,
    )

    ResolutionService._validate_output(result.output, payload)
