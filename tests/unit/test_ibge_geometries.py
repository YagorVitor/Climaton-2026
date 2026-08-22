import httpx2
import pytest

from app.integrations.ibge.geometries import IbgeGeometryError, IbgeGeometryProvider


async def test_ibge_geometry_uses_allowlisted_resource_and_geojson_format() -> None:
    requests: list[httpx2.Request] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        requests.append(request)
        return httpx2.Response(
            200,
            request=request,
            json={
                "type": "FeatureCollection",
                "features": [
                    {
                        "type": "Feature",
                        "properties": {},
                        "geometry": {
                            "type": "Polygon",
                            "coordinates": [[[-48, -16], [-47, -16], [-47, -15], [-48, -16]]],
                        },
                    }
                ],
            },
        )

    provider = IbgeGeometryProvider(transport=httpx2.MockTransport(handler))
    payload = await provider.fetch(entity_id="5300108", entity_type="Distrito Federal")

    assert isinstance(payload, dict)
    assert requests[0].url.path == "/api/v3/malhas/municipios/5300108"
    assert requests[0].url.params["qualidade"] == "minima"
    assert requests[0].url.params["formato"] == "application/vnd.geo+json"


async def test_ibge_geometry_rejects_untrusted_identifier_before_http() -> None:
    provider = IbgeGeometryProvider(
        transport=httpx2.MockTransport(
            lambda request: pytest.fail(f"unexpected request: {request.url}")
        )
    )

    with pytest.raises(IbgeGeometryError):
        await provider.fetch(entity_id="../5300108", entity_type="Município")
