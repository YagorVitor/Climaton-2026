"""Narrow adapter for simplified official IBGE geographic meshes."""

import asyncio
from collections.abc import Callable

import httpx2


class IbgeGeometryError(Exception):
    """The official geometry could not be retrieved safely."""


class IbgeGeometryProvider:
    def __init__(
        self,
        *,
        base_url: str = "https://servicodados.ibge.gov.br",
        timeout_seconds: float = 20,
        max_attempts: int = 3,
        transport: httpx2.AsyncBaseTransport | None = None,
        sleep: Callable[[float], object] | None = None,
    ) -> None:
        self._base_url = base_url
        self._timeout = httpx2.Timeout(timeout_seconds)
        self._max_attempts = max_attempts
        self._transport = transport
        self._sleep = sleep

    async def fetch(self, *, entity_id: str, entity_type: str) -> object:
        if not entity_id.isdigit() or len(entity_id) not in {2, 7}:
            raise IbgeGeometryError("IBGE entity identifier must contain 2 or 7 digits")
        resource = "estados" if entity_type == "Estado" else "municipios"
        path = f"/api/v3/malhas/{resource}/{entity_id}"
        params = {"formato": "application/vnd.geo+json", "qualidade": "minima"}
        for attempt in range(1, self._max_attempts + 1):
            try:
                async with httpx2.AsyncClient(
                    base_url=self._base_url,
                    timeout=self._timeout,
                    transport=self._transport,
                    follow_redirects=False,
                ) as client:
                    response = await client.get(path, params=params)
                response.raise_for_status()
                payload = response.json()
                if not isinstance(payload, dict) or payload.get("type") not in {
                    "Feature",
                    "FeatureCollection",
                    "Polygon",
                    "MultiPolygon",
                }:
                    raise ValueError("IBGE response is not supported GeoJSON")
                return payload
            except (httpx2.HTTPError, ValueError) as exc:
                if attempt == self._max_attempts:
                    raise IbgeGeometryError("IBGE geometry request failed") from exc
                delay = 0.2 * (2 ** (attempt - 1))
                if self._sleep is None:
                    await asyncio.sleep(delay)
                else:
                    result = self._sleep(delay)
                    if hasattr(result, "__await__"):
                        await result
        raise AssertionError("unreachable")
