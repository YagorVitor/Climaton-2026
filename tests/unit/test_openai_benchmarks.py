"""Benchmark-similarity Responses API adapter tests using MockTransport only."""

import json

import httpx2
import pytest

from app.integrations.openai.benchmarks import (
    BenchmarkSimilarityModelContractError,
    OpenAiResponsesBenchmarkSimilarityModel,
)
from app.modules.ai.prompts import (
    BENCHMARK_SIMILARITY_INSTRUCTIONS,
    BENCHMARK_SIMILARITY_PROMPT_VERSION,
    BENCHMARK_SIMILARITY_SCHEMA_VERSION,
)
from app.modules.auth.models import Sector
from app.modules.benchmarks.models import (
    BenchmarkSimilarityCandidate,
    BenchmarkSimilarityInput,
    BenchmarkSimilarityMatch,
    BenchmarkSimilarityOutput,
    BenchmarkTargetProblem,
)
from app.modules.benchmarks.service import BenchmarkService


def _input() -> BenchmarkSimilarityInput:
    return BenchmarkSimilarityInput(
        target=BenchmarkTargetProblem(
            problem_id="problem-synthetic",
            axis_name="Governance",
            component_identifier="component-a",
            item_identifier="item-a",
            source_description="Baixa maturidade no item avaliado.",
            sector=Sector.ENVIRONMENT,
        ),
        candidates=[
            BenchmarkSimilarityCandidate(
                benchmark_case_id="case-synthetic",
                axis_name="Governance",
                component_identifier="component-b",
                item_identifier="item-b",
                sector=Sector.ENVIRONMENT,
                report_title="Relato institucional sintético",
                problem_context="O gestor relatou uma lacuna de governança.",
                actions_reported=["Foi relatada a formalização de um fluxo interno."],
                outcomes_reported=["Foi relatada a adoção do fluxo."],
            )
        ],
    )


async def test_benchmark_similarity_adapter_is_stateless_bounded_and_has_no_tools() -> None:
    captured: dict[str, object] = {}
    output = BenchmarkSimilarityOutput(
        matches=[
            BenchmarkSimilarityMatch(
                benchmark_case_id="case-synthetic",
                similar=True,
                confidence=0.82,
                explanation="Os contextos de governança são semelhantes.",
                case_title="Fluxo de governança formalizado",
                case_summary=(
                    "O gestor relatou uma lacuna de governança "
                    "e a adoção de um fluxo interno formalizado."
                ),
            )
        ]
    )

    def handler(request: httpx2.Request) -> httpx2.Response:
        captured.update(json.loads(request.content))
        return httpx2.Response(
            200,
            request=request,
            json={
                "id": "resp_benchmark_synthetic",
                "status": "completed",
                "output": [
                    {
                        "type": "message",
                        "content": [{"type": "output_text", "text": output.model_dump_json()}],
                    }
                ],
                "usage": {"input_tokens": 80, "output_tokens": 30, "total_tokens": 110},
            },
        )

    model = OpenAiResponsesBenchmarkSimilarityModel(
        api_key="synthetic-test-key",
        base_url="https://api.openai.com/v1",
        model="gpt-5.6-luna",
        reasoning_effort="low",
        timeout_seconds=1,
        max_attempts=1,
        max_output_tokens=2_000,
        instructions=BENCHMARK_SIMILARITY_INSTRUCTIONS,
        prompt_version=BENCHMARK_SIMILARITY_PROMPT_VERSION,
        schema_version=BENCHMARK_SIMILARITY_SCHEMA_VERSION,
        transport=httpx2.MockTransport(handler),
    )
    result = await model.classify(
        _input(), ai_run_id="ai-run-benchmark", safety_identifier="synthetic-safety-id"
    )

    assert result.output.matches[0].similar is True
    assert captured["model"] == "gpt-5.6-luna"
    assert captured["store"] is False
    assert captured["max_output_tokens"] == 2_000
    assert captured["reasoning"] == {"effort": "low"}
    assert "tools" not in captured
    assert "conversation" not in captured
    assert "previous_response_id" not in captured
    assert captured["text"]["format"]["strict"] is True  # type: ignore[index]
    assert captured["metadata"]["purpose"] == "benchmark_similarity"  # type: ignore[index]
    assert result.output.matches[0].case_title == "Fluxo de governança formalizado"
    assert result.output.matches[0].case_summary


def test_old_stored_comparisons_remain_readable_but_cannot_be_new_generations() -> None:
    old = BenchmarkSimilarityOutput(
        matches=[
            BenchmarkSimilarityMatch(
                benchmark_case_id="case-synthetic",
                similar=True,
                confidence=0.8,
                explanation="O problema e o caso dependem da definição de responsabilidades.",
            )
        ]
    )
    assert old.matches[0].case_summary is None
    with pytest.raises(BenchmarkSimilarityModelContractError):
        OpenAiResponsesBenchmarkSimilarityModel._parse_response(
            {
                "id": "old-result",
                "status": "completed",
                "output": [
                    {
                        "type": "message",
                        "content": [
                            {
                                "type": "output_text",
                                "text": old.model_dump_json(),
                            }
                        ],
                    }
                ],
            },
            latency_ms=1,
        )


@pytest.mark.parametrize("field", ["case_title", "case_summary"])
def test_generated_narrative_must_not_expose_contact_information(field: str) -> None:
    values = dict(
        benchmark_case_id="case-synthetic",
        similar=True,
        confidence=0.8,
        explanation="O caso organizou os encaminhamentos de uma lacuna de governança.",
        case_title="Organização de encaminhamentos",
        case_summary="Foi definido um fluxo interno.",
    )
    values[field] = "Consulte pessoa@example.com para conhecer os encaminhamentos."
    output = BenchmarkSimilarityOutput(matches=[BenchmarkSimilarityMatch.model_validate(values)])
    with pytest.raises(BenchmarkSimilarityModelContractError):
        BenchmarkService._validate_similarity_output(output, _input().candidates)
