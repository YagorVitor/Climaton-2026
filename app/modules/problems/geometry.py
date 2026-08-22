"""Deterministic validation and aggregation for regional GeoJSON boundaries."""

from collections.abc import Mapping, Sequence
from itertools import pairwise
from typing import cast

from app.modules.problems.models import (
    GeoBoundingBox,
    GeoMultiPolygon,
    GeoPoint,
    GeoPolygon,
    RegionalGeometry,
)

Boundary = GeoPolygon | GeoMultiPolygon
Position = tuple[float, float]
Ring = list[Position]
PolygonCoordinates = list[Ring]


def _mapping(value: object, *, label: str) -> Mapping[str, object]:
    if not isinstance(value, Mapping):
        raise ValueError(f"{label} must be a JSON object")
    return cast(Mapping[str, object], value)


def _parse_geometry(value: object) -> Boundary:
    geometry = _mapping(value, label="geometry")
    geometry_type = geometry.get("type")
    if geometry_type == "Polygon":
        return GeoPolygon.model_validate(geometry)
    if geometry_type == "MultiPolygon":
        return GeoMultiPolygon.model_validate(geometry)
    raise ValueError("regional boundary must be a GeoJSON Polygon or MultiPolygon")


def boundary_from_geojson(payload: object) -> Boundary:
    """Extract one boundary from a Geometry, Feature or FeatureCollection."""

    root = _mapping(payload, label="GeoJSON")
    root_type = root.get("type")
    if root_type in {"Polygon", "MultiPolygon"}:
        return _parse_geometry(root)
    if root_type == "Feature":
        return _parse_geometry(root.get("geometry"))
    if root_type != "FeatureCollection":
        raise ValueError("unsupported GeoJSON root type")

    raw_features = root.get("features")
    if not isinstance(raw_features, Sequence) or isinstance(raw_features, (str, bytes)):
        raise ValueError("FeatureCollection.features must be an array")
    if not raw_features:
        raise ValueError("FeatureCollection must contain at least one feature")

    polygons: list[PolygonCoordinates] = []
    fingerprints: set[str] = set()
    for raw_feature in raw_features:
        feature = _mapping(raw_feature, label="feature")
        boundary = _parse_geometry(feature.get("geometry"))
        fingerprint = boundary.model_dump_json()
        if fingerprint in fingerprints:
            raise ValueError("FeatureCollection contains a duplicate geometry")
        fingerprints.add(fingerprint)
        if isinstance(boundary, GeoPolygon):
            polygons.append(boundary.coordinates)
        else:
            polygons.extend(boundary.coordinates)

    if len(polygons) == 1:
        return GeoPolygon(coordinates=polygons[0])
    return GeoMultiPolygon(coordinates=polygons)


def _polygons(boundary: Boundary) -> list[PolygonCoordinates]:
    if isinstance(boundary, GeoPolygon):
        return [boundary.coordinates]
    return boundary.coordinates


def _ring_area_centroid(ring: Ring) -> tuple[float, Position]:
    cross_sum = 0.0
    longitude_sum = 0.0
    latitude_sum = 0.0
    for current, following in pairwise(ring):
        cross = current[0] * following[1] - following[0] * current[1]
        cross_sum += cross
        longitude_sum += (current[0] + following[0]) * cross
        latitude_sum += (current[1] + following[1]) * cross
    if abs(cross_sum) < 1e-12:
        raise ValueError("regional boundary contains a zero-area ring")
    return (
        abs(cross_sum) / 2,
        (longitude_sum / (3 * cross_sum), latitude_sum / (3 * cross_sum)),
    )


def _polygon_area_centroid(polygon: PolygonCoordinates) -> tuple[float, Position]:
    weighted_longitude = 0.0
    weighted_latitude = 0.0
    area = 0.0
    for index, ring in enumerate(polygon):
        ring_area, ring_centroid = _ring_area_centroid(ring)
        weight = ring_area if index == 0 else -ring_area
        area += weight
        weighted_longitude += ring_centroid[0] * weight
        weighted_latitude += ring_centroid[1] * weight
    if area <= 1e-12:
        raise ValueError("regional boundary holes cannot consume its exterior area")
    return area, (weighted_longitude / area, weighted_latitude / area)


def regional_geometry_from_geojson(
    payload: object,
    *,
    source_id: str,
    source_version: str,
) -> RegionalGeometry:
    """Build a reproducible camera and boundary contract from trusted GeoJSON."""

    boundary = boundary_from_geojson(payload)
    polygons = _polygons(boundary)
    positions = [position for polygon in polygons for ring in polygon for position in ring]
    longitudes = [position[0] for position in positions]
    latitudes = [position[1] for position in positions]
    bounding_box = GeoBoundingBox(
        coordinates=(min(longitudes), min(latitudes), max(longitudes), max(latitudes))
    )

    area = 0.0
    weighted_longitude = 0.0
    weighted_latitude = 0.0
    for polygon in polygons:
        polygon_area, polygon_centroid = _polygon_area_centroid(polygon)
        area += polygon_area
        weighted_longitude += polygon_centroid[0] * polygon_area
        weighted_latitude += polygon_centroid[1] * polygon_area
    centroid = GeoPoint(coordinates=(weighted_longitude / area, weighted_latitude / area))
    return RegionalGeometry(
        centroid=centroid,
        bounding_box=bounding_box,
        boundary=boundary,
        source_id=source_id,
        source_version=source_version,
    )
