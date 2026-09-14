"""Responses API adapter for structured benchmark similarity classification."""

import asyncio
import json
import logging
from collections.abc import Awaitable, Callable
from time import monotonic
from typing import Any, Protocol

import httpx2
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.integrations.openai.responses import ModelUsage
from app.modules.benchmarks.models import (
    BenchmarkNarrativeOutput,
    BenchmarkSimilarityInput,
    BenchmarkSimilarityOutput,
)

logger = logging.getLogger(__name__)


class BenchmarkSimilarityModelError(Exception):
    """Base provider failure without sensitive response details."""


class BenchmarkSimilarityModelUnavailableError(BenchmarkSimilarityModelError):
    """Provider is disabled, unavailable, or exhausted transport retries."""


class BenchmarkSimilarityModelContractError(BenchmarkSimilarityModelError):
    """Provider refused or returned an invalid structured classification."""


class BenchmarkSimilarityModelResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    response_id: str
    output: BenchmarkSimilarityOutput
    usage: ModelUsage
    latency_ms: int = Field(ge=0)


class BenchmarkSimilarityModel(Protocol):
    async def classify(
        self,
        payload: BenchmarkSimilarityInput,
        *,
        ai_run_id: str,
        safety_identifier: str,
    ) -> BenchmarkSimilarityModelResult: ...


class _ResponseContent(BaseModel):
    type: str
    text: str | None = None
    refusal: str | None = None


class _ResponseOutput(BaseModel):
    type: str
    content: list[_ResponseContent] = Field(default_factory=list)


class _ResponseEnvelope(BaseModel):
    id: str
    status: str
    output: list[_ResponseOutput] = Field(default_factory=list)
    usage: ModelUsage = Field(default_factory=ModelUsage)


class OpenAiResponsesBenchmarkSimilarityModel:
    """Classify sanitized candidates without tools, provider storage, or contact data."""

    def __init__(
        self,
        *,
        api_key: str,
        base_url: str,
        model: str,
        reasoning_effort: str,
        timeout_seconds: float,
        max_attempts: int,
        max_output_tokens: int,
        instructions: str,
        prompt_version: str,
        schema_version: str,
        transport: httpx2.AsyncBaseTransport | None = None,
        sleep: Callable[[float], Awaitable[None]] | None = None,
    ) -> None:
        self._api_key = api_key
        self._base_url = base_url
        self._model = model
        self._reasoning_effort = reasoning_effort
        self._timeout = httpx2.Timeout(timeout_seconds)
        self._max_attempts = max_attempts
        self._max_output_tokens = max_output_tokens
        self._instructions = instructions
        self._prompt_version = prompt_version
        self._schema_version = schema_version
        self._transport = transport
        self._sleep = sleep or asyncio.sleep

    async def classify(
        self,
        payload: BenchmarkSimilarityInput,
        *,
        ai_run_id: str,
        safety_identifier: str,
    ) -> BenchmarkSimilarityModelResult:
        body = self._request_body(payload, ai_run_id=ai_run_id, safety_identifier=safety_identifier)
        started_at = monotonic()
        for attempt in range(1, self._max_attempts + 1):
            try:
                async with httpx2.AsyncClient(
                    base_url=self._base_url,
                    timeout=self._timeout,
                    transport=self._transport,
                    follow_redirects=False,
                    headers={
                        "Authorization": f"Bearer {self._api_key}",
                        "Content-Type": "application/json",
                    },
                ) as client:
                    response = await client.post("/responses", json=body)
                if response.status_code in {408, 409, 429} or response.status_code >= 500:
                    raise httpx2.HTTPStatusError(
                        "retryable OpenAI response",
                        request=response.request,
                        response=response,
                    )
                response.raise_for_status()
                result = self._parse_response(
                    response.json(), latency_ms=int((monotonic() - started_at) * 1_000)
                )
                logger.info(
                    "openai benchmark similarity completed",
                    extra={
                        "ai_run_id": ai_run_id,
                        "model": self._model,
                        "response_id": result.response_id,
                        "input_tokens": result.usage.input_tokens,
                        "output_tokens": result.usage.output_tokens,
                        "latency_ms": result.latency_ms,
                    },
                )
                return result
            except BenchmarkSimilarityModelContractError:
                raise
            except (httpx2.HTTPError, ValueError, ValidationError) as exc:
                if attempt == self._max_attempts:
                    raise BenchmarkSimilarityModelUnavailableError(
                        "OpenAI benchmark similarity request failed"
                    ) from exc
                await self._sleep(0.25 * (2 ** (attempt - 1)))
        raise AssertionError("unreachable")

    def _request_body(
        self,
        payload: BenchmarkSimilarityInput,
        *,
        ai_run_id: str,
        safety_identifier: str,
    ) -> dict[str, Any]:
        return {
            "model": self._model,
            "instructions": self._instructions,
            "input": [
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "input_text",
                            "text": json.dumps(
                                payload.model_dump(mode="json"),
                                ensure_ascii=False,
                                separators=(",", ":"),
                                sort_keys=True,
                            ),
                        }
                    ],
                }
            ],
            "reasoning": {"effort": self._reasoning_effort},
            "text": {
                "format": {
                    "type": "json_schema",
                    "name": "climaton_benchmark_similarity",
                    "description": "Similarity classification for reviewed institutional cases.",
                    "schema": BenchmarkNarrativeOutput.model_json_schema(),
                    "strict": True,
                }
            },
            "max_output_tokens": self._max_output_tokens,
            "store": False,
            "safety_identifier": safety_identifier,
            "metadata": {
                "ai_run_id": ai_run_id,
                "purpose": "benchmark_similarity",
                "prompt_version": self._prompt_version,
                "schema_version": self._schema_version,
            },
        }

    @staticmethod
    def _parse_response(document: object, *, latency_ms: int) -> BenchmarkSimilarityModelResult:
        envelope = _ResponseEnvelope.model_validate(document)
        if envelope.status != "completed":
            raise BenchmarkSimilarityModelContractError("OpenAI response did not complete")
        texts: list[str] = []
        refused = False
        for output in envelope.output:
            if output.type != "message":
                continue
            for content in output.content:
                if content.type == "refusal" or content.refusal:
                    refused = True
                if content.type == "output_text" and content.text:
                    texts.append(content.text)
        if refused or len(texts) != 1:
            raise BenchmarkSimilarityModelContractError(
                "OpenAI response has no single structured output"
            )
        try:
            narrative = BenchmarkNarrativeOutput.model_validate_json(texts[0])
            parsed = BenchmarkSimilarityOutput.model_validate(narrative.model_dump())
        except ValidationError as exc:
            raise BenchmarkSimilarityModelContractError(
                "OpenAI structured benchmark similarity is invalid"
            ) from exc
        return BenchmarkSimilarityModelResult(
            response_id=envelope.id,
            output=parsed,
            usage=envelope.usage,
            latency_ms=latency_ms,
        )


class DisabledBenchmarkSimilarityModel:
    """Fail closed when no OpenAI credential is configured."""

    async def classify(
        self,
        payload: BenchmarkSimilarityInput,
        *,
        ai_run_id: str,
        safety_identifier: str,
    ) -> BenchmarkSimilarityModelResult:
        del payload, ai_run_id, safety_identifier
        raise BenchmarkSimilarityModelUnavailableError("OpenAI integration is disabled")
