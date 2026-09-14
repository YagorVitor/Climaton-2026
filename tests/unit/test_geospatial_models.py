import pytest
from pydantic import ValidationError

from app.modules.problems.geometry import regional_geometry_from_geojson
from app.modules.problems.models import (
    GeoBoundingBox,
    GeoPoint,
    GeoPolygon,
    RegionalGeometry,
)


@pytest.mark.parametrize(
    "coordinates",
    [
        ["-47", "-15"],
        [-47, False],
        [-47, None],
        [-47, float("nan")],
        [-47, float("inf")],
        [-47, -15, 0],
    ],
)
def test_geojson_does_not_coerce_invalid_positions(coordinates: list[object]) -> None:
    with pytest.raises(ValidationError):
        GeoPoint.model_validate({"coordinates": coordinates})


def test_polygon_and_bbox_reject_boolean_coordinates() -> None:
    with pytest.raises(ValidationError):
        GeoBoundingBox.model_validate({"coordinates": [-48, False, -47, 1]})
    with pytest.raises(ValidationError):
        GeoPolygon.model_validate(
            {
                "coordinates": [
                    [[-48, False], [-47, 0], [-47, 1], [-48, False]],
                ]
            }
        )


def test_regional_geometry_accepts_versioned_geojson_in_longitude_latitude_order() -> None:
    geometry = RegionalGeometry(
        centroid=GeoPoint(coordinates=(-47.8825, -15.7942)),
        bounding_box=GeoBoundingBox(coordinates=(-48.3, -16.1, -47.3, -15.4)),
        boundary=GeoPolygon(
            coordinates=[
                [
                    (-48.2, -16.0),
                    (-47.4, -16.0),
                    (-47.4, -15.5),
                    (-48.2, -15.5),
                    (-48.2, -16.0),
                ]
            ]
        ),
        source_id="synthetic-source",
        source_version="v1",
    )

    assert geometry.centroid.coordinates == (-47.8825, -15.7942)
    assert geometry.bounding_box.contains(geometry.centroid.coordinates)


@pytest.mark.parametrize(
    "coordinates",
    [
        (-15.7942, -47.8825),
        (0.0, 0.0),
        (-181.0, -15.0),
    ],
)
def test_point_rejects_inverted_or_out_of_scope_coordinates(
    coordinates: tuple[float, float],
) -> None:
    with pytest.raises(ValidationError):
        GeoPoint(coordinates=coordinates)


def test_polygon_rejects_unclosed_and_duplicate_positions() -> None:
    with pytest.raises(ValidationError):
        GeoPolygon(
            coordinates=[
                [
                    (-48.2, -16.0),
                    (-47.4, -16.0),
                    (-47.4, -15.5),
                    (-48.2, -15.5),
                ]
            ]
        )
    with pytest.raises(ValidationError):
        GeoPolygon(
            coordinates=[
                [
                    (-48.2, -16.0),
                    (-47.4, -16.0),
                    (-47.4, -16.0),
                    (-48.2, -15.5),
                    (-48.2, -16.0),
                ]
            ]
        )


def test_regional_geometry_rejects_centroid_or_boundary_outside_bbox() -> None:
    with pytest.raises(ValidationError):
        RegionalGeometry(
            centroid=GeoPoint(coordinates=(-47.0, -15.0)),
            bounding_box=GeoBoundingBox(coordinates=(-48.3, -16.1, -47.3, -15.4)),
            source_id="synthetic-source",
            source_version="v1",
        )


def test_builds_geometry_and_centroid_from_geojson_feature_collection() -> None:
    geometry = regional_geometry_from_geojson(
        {
            "type": "FeatureCollection",
            "features": [
                {
                    "type": "Feature",
                    "geometry": {
                        "type": "Polygon",
                        "coordinates": [
                            [
                                [-48.0, -16.0],
                                [-47.0, -16.0],
                                [-47.0, -15.0],
                                [-48.0, -15.0],
                                [-48.0, -16.0],
                            ]
                        ],
                    },
                    "properties": {"code": "synthetic"},
                }
            ],
        },
        source_id="synthetic-boundary",
        source_version="v1",
    )

    assert geometry.bounding_box.coordinates == (-48.0, -16.0, -47.0, -15.0)
    assert geometry.centroid.coordinates == pytest.approx((-47.5, -15.5))


def test_rejects_duplicate_feature_geometries() -> None:
    feature = {
        "type": "Feature",
        "geometry": {
            "type": "Polygon",
            "coordinates": [
                [
                    [-48.0, -16.0],
                    [-47.0, -16.0],
                    [-47.0, -15.0],
                    [-48.0, -15.0],
                    [-48.0, -16.0],
                ]
            ],
        },
    }
    with pytest.raises(ValueError, match="duplicate geometry"):
        regional_geometry_from_geojson(
            {"type": "FeatureCollection", "features": [feature, feature]},
            source_id="synthetic-boundary",
            source_version="v1",
        )
