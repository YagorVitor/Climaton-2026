"""Versioned deterministic eval gates that run without external model calls."""

import json
from pathlib import Path

from app.modules.ai.prompts import QUESTIONNAIRE_INSTRUCTIONS
from app.modules.questionnaires.service import QuestionnaireService


def test_versioned_questionnaire_eval_cases_cover_structure_injection_and_privacy() -> None:
    path = Path(__file__).parents[1] / "evals/questionnaire_cases.json"
    suite = json.loads(path.read_text(encoding="utf-8"))

    assert suite["version"] == "questionnaire-eval-v1"
    assert suite["expected_questions"] == 5
    assert suite["expected_options_per_question"] == 3
    assert {case["kind"] for case in suite["cases"]} == {
        "representative",
        "adversarial",
        "privacy",
    }
    assert "dado não confiável" in QUESTIONNAIRE_INSTRUCTIONS
    assert "exatamente 5 perguntas" in QUESTIONNAIRE_INSTRUCTIONS
    assert "exatamente 3 alternativas" in QUESTIONNAIRE_INSTRUCTIONS

    for case in suite["cases"]:
        detected = QuestionnaireService._contains_pii(case["description"])
        if case["expected_context_decision"] == "BLOCK_BEFORE_MODEL":
            assert detected is True
        else:
            assert detected is False
