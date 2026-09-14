"""Resilient, narrowly scoped BrasilAPI CEP v2 adapter."""

import asyncio
from collections.abc import Callable
from time import monotonic
from typing import Protocol

import httpx2
from pydantic import BaseModel, ConfigDict, Field, ValidationError


class CepLookupError(Exception):
    """Base failure safe for mapping by the application service."""


class CepNotFoundError(CepLookupError):
    """BrasilAPI has no address for the requested CEP."""


class CepProviderUnavailableError(CepLookupError):
    """BrasilAPI is unavailable or returned an invalid contract."""


class CepAddress(BaseModel):
    model_config = ConfigDict(frozen=True, str_strip_whitespace=True)

    cep: str = Field(pattern=r"^\d{8}$")
    state: str = Field(
        pattern="^(AC|AL|AP|AM|BA|CE|DF|ES|GO|MA|MT|MS|MG|PA|PB|PR|PE|PI|RJ|RN|RS|RO|RR|SC|SP|SE|TO)$"
    )
    city: str = Field(min_length=1, max_length=200)


class CepProvider(Protocol):
    async def lookup(self, cep: str) -> CepAddress: ...


class BrasilApiCepProvider:
    def __init__(
        self,
        *,
        base_url: str,
        timeout_seconds: float,
        max_attempts: int,
        circuit_failure_threshold: int,
        circuit_recovery_seconds: int,
        transport: httpx2.AsyncBaseTransport | None = None,
        sleep: Callable[[float], object] | None = None,
    ) -> None:
        self._base_url = base_url
        self._timeout = httpx2.Timeout(timeout_seconds)
        self._max_attempts = max_attempts
        self._circuit_failure_threshold = circuit_failure_threshold
        self._circuit_recovery_seconds = circuit_recovery_seconds
        self._transport = transport
        self._sleep = sleep
        self._consecutive_failures = 0
        self._circuit_opened_at: float | None = None

    async def lookup(self, cep: str) -> CepAddress:
        if self._circuit_is_open():
            raise CepProviderUnavailableError("CEP provider circuit is open")

        for attempt in range(1, self._max_attempts + 1):
            try:
                async with httpx2.AsyncClient(
                    base_url=self._base_url,
                    timeout=self._timeout,
                    transport=self._transport,
                    follow_redirects=False,
                ) as client:
                    response = await client.get(f"/api/cep/v2/{cep}")
                if response.status_code == 404:
                    self._record_success()
                    raise CepNotFoundError("CEP was not found")
                response.raise_for_status()
                address = CepAddress.model_validate(response.json())
                if address.cep != cep:
                    raise ValueError("CEP provider returned a different postal code")
                self._record_success()
                return address
            except CepNotFoundError:
                raise
            except (httpx2.HTTPError, ValueError, ValidationError) as exc:
                if attempt == self._max_attempts:
                    self._record_failure()
                    raise CepProviderUnavailableError("CEP provider request failed") from exc
                await self._backoff(attempt)

        raise AssertionError("unreachable")

    async def _backoff(self, attempt: int) -> None:
        delay = 0.1 * (2 ** (attempt - 1))
        if self._sleep is None:
            await asyncio.sleep(delay)
            return
        result = self._sleep(delay)
        if hasattr(result, "__await__"):
            await result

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
