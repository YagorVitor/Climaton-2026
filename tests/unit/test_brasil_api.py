import httpx2
import pytest

from app.integrations.brasil_api.cep import (
    BrasilApiCepProvider,
    CepNotFoundError,
    CepProviderUnavailableError,
)


def _provider(
    transport: httpx2.AsyncBaseTransport, *, max_attempts: int = 3
) -> BrasilApiCepProvider:
    async def no_sleep(_delay: float) -> None:
        return None

    return BrasilApiCepProvider(
        base_url="https://brasilapi.com.br",
        timeout_seconds=1,
        max_attempts=max_attempts,
        circuit_failure_threshold=2,
        circuit_recovery_seconds=30,
        transport=transport,
        sleep=no_sleep,
    )


async def test_cep_provider_validates_the_official_contract() -> None:
    def handler(request: httpx2.Request) -> httpx2.Response:
        assert str(request.url) == "https://brasilapi.com.br/api/cep/v2/70040900"
        return httpx2.Response(
            200, request=request, json={"cep": "70040900", "state": "DF", "city": "Brasília"}
        )

    transport = httpx2.MockTransport(handler)

    address = await _provider(transport).lookup("70040900")

    assert address.city == "Brasília"
    assert address.state == "DF"


async def test_cep_provider_does_not_retry_not_found() -> None:
    calls = 0

    def handler(request: httpx2.Request) -> httpx2.Response:
        nonlocal calls
        calls += 1
        return httpx2.Response(404, request=request)

    with pytest.raises(CepNotFoundError):
        await _provider(httpx2.MockTransport(handler)).lookup("00000000")
    assert calls == 1


async def test_cep_provider_retries_transient_failures() -> None:
    calls = 0

    def handler(request: httpx2.Request) -> httpx2.Response:
        nonlocal calls
        calls += 1
        if calls < 3:
            return httpx2.Response(503, request=request)
        return httpx2.Response(
            200,
            request=request,
            json={"cep": "01001000", "state": "SP", "city": "São Paulo"},
        )

    address = await _provider(httpx2.MockTransport(handler)).lookup("01001000")

    assert calls == 3
    assert address.state == "SP"


async def test_cep_provider_rejects_invalid_response_contract() -> None:
    transport = httpx2.MockTransport(
        lambda request: httpx2.Response(200, request=request, json={"unexpected": True})
    )

    with pytest.raises(CepProviderUnavailableError):
        await _provider(transport, max_attempts=1).lookup("70040900")


@pytest.mark.parametrize(
    "patch",
    [
        {"cep": "01001000"},
        {"cep": "abcdefgh"},
        {"state": "ZZ"},
        {"city": "   "},
    ],
)
async def test_cep_provider_never_uses_mismatched_or_invalid_location(
    patch: dict[str, str],
) -> None:
    transport = httpx2.MockTransport(
        lambda request: httpx2.Response(
            200,
            request=request,
            json={"cep": "70040900", "state": "DF", "city": "Brasília", **patch},
        )
    )
    with pytest.raises(CepProviderUnavailableError):
        await _provider(transport, max_attempts=1).lookup("70040900")
