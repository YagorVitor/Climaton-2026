"""Stateless Responses API adapter for the scoped temporary chatbot."""

import asyncio
import json
import logging
from collections.abc import Awaitable, Callable
from time import monotonic
from typing import Any, Protocol

import httpx2
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.integrations.openai.responses import ModelUsage
from app.modules.chat.models import ChatModelInput, ChatModelOutput

logger = logging.getLogger(__name__)


class ChatModelError(Exception):
    """Base provider failure without response content or credentials."""


class ChatModelUnavailableError(ChatModelError):
    """Provider is disabled, unavailable, or exhausted transport retries."""


class ChatModelContractError(ChatModelError):
    """Provider refused or returned an invalid structured response."""


class ChatModelResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    response_id: str
    output: ChatModelOutput
    usage: ModelUsage
    latency_ms: int = Field(ge=0)


class ChatModel(Protocol):
    async def respond(
        self,
        payload: ChatModelInput,
        *,
        ai_run_id: str,
        safety_identifier: str,
    ) -> ChatModelResult: ...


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


class OpenAiResponsesChatModel:
    """Run one stateless, schema-bound turn without tools or provider-side storage."""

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
        circuit_failure_threshold: int,
        circuit_recovery_seconds: int,
        instructions: str,
        prompt_version: str,
        schema_version: str,
        purpose: str = "chat_response",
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
        self._circuit_failure_threshold = circuit_failure_threshold
        self._circuit_recovery_seconds = circuit_recovery_seconds
        self._instructions = instructions
        self._prompt_version = prompt_version
        self._schema_version = schema_version
        self._purpose = purpose
        self._transport = transport
        self._sleep = sleep or asyncio.sleep
        self._consecutive_failures = 0
        self._circuit_opened_at: float | None = None

    async def respond(
        self,
        payload: BaseModel,
        *,
        ai_run_id: str,
        safety_identifier: str,
    ) -> ChatModelResult:
        if self._circuit_is_open():
            raise ChatModelUnavailableError("OpenAI circuit is open")
        request_body = self._request_body(
            payload,
            ai_run_id=ai_run_id,
            safety_identifier=safety_identifier,
        )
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
                    response = await client.post("/responses", json=request_body)
                if self._is_retryable(response.status_code):
                    raise httpx2.HTTPStatusError(
                        "retryable OpenAI response",
                        request=response.request,
                        response=response,
                    )
                response.raise_for_status()
                result = self._parse_response(
                    response.json(), latency_ms=int((monotonic() - started_at) * 1_000)
                )
                self._record_success()
                logger.info(
                    "openai scoped chat completed",
                    extra={
                        "ai_run_id": ai_run_id,
                        "model": self._model,
                        "response_id": result.response_id,
                        "input_tokens": result.usage.input_tokens,
                        "output_tokens": result.usage.output_tokens,
                        "latency_ms": result.latency_ms,
                        "scope_status": result.output.scope_status.value,
                    },
                )
                return result
            except ChatModelContractError:
                self._record_failure()
                raise
            except (httpx2.HTTPError, ValueError, ValidationError) as exc:
                if isinstance(exc, httpx2.HTTPStatusError) and not self._is_retryable(
                    exc.response.status_code
                ):
                    self._record_failure()
                    raise ChatModelUnavailableError("OpenAI request was rejected") from exc
                if attempt == self._max_attempts:
                    self._record_failure()
                    raise ChatModelUnavailableError("OpenAI request failed") from exc
                await self._sleep(0.25 * (2 ** (attempt - 1)))
        raise AssertionError("unreachable")

    def _request_body(
        self,
        payload: BaseModel,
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
                    "name": "climaton_scoped_chat_response",
                    "description": "One scoped answer or a safe out-of-scope classification.",
                    "schema": ChatModelOutput.model_json_schema(),
                    "strict": True,
                }
            },
            "max_output_tokens": self._max_output_tokens,
            "store": False,
            "safety_identifier": safety_identifier,
            "metadata": {
                "ai_run_id": ai_run_id,
                "purpose": self._purpose,
                "prompt_version": self._prompt_version,
                "schema_version": self._schema_version,
            },
        }

    @staticmethod
    def _parse_response(document: object, *, latency_ms: int) -> ChatModelResult:
        envelope = _ResponseEnvelope.model_validate(document)
        if envelope.status != "completed":
            raise ChatModelContractError("OpenAI response did not complete")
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
            raise ChatModelContractError("OpenAI response has no single structured output")
        try:
            parsed = ChatModelOutput.model_validate_json(texts[0])
        except ValidationError as exc:
            raise ChatModelContractError("OpenAI structured chat response is invalid") from exc
        return ChatModelResult(
            response_id=envelope.id,
            output=parsed,
            usage=envelope.usage,
            latency_ms=latency_ms,
        )

    @staticmethod
    def _is_retryable(status_code: int) -> bool:
        return status_code in {408, 409, 429} or status_code >= 500

    def _circuit_is_open(self) -> bool:
        if self._circuit_opened_at is None:
            return False
        if monotonic() - self._circuit_opened_at >= self._circuit_recovery_seconds:
            self._circuit_opened_at = None
            self._consecutive_failures = 0
            return False
        return True

    def _record_success(self) -> None:
        self._consecutive_failures = 0
        self._circuit_opened_at = None

    def _record_failure(self) -> None:
        self._consecutive_failures += 1
        if self._consecutive_failures >= self._circuit_failure_threshold:
            self._circuit_opened_at = monotonic()


class DisabledChatModel:
    async def respond(
        self,
        payload: ChatModelInput,
        *,
        ai_run_id: str,
        safety_identifier: str,
    ) -> ChatModelResult:
        del payload, ai_run_id, safety_identifier
        raise ChatModelUnavailableError("OpenAI integration is not configured")
