"""CPF verification contract; no external provider is approved yet."""

from typing import Protocol

from pydantic import BaseModel, ConfigDict


class CpfVerificationResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    verified: bool
    provider_reference: str | None = None


class CpfVerificationProvider(Protocol):
    async def verify(self, cpf: str) -> CpfVerificationResult: ...
