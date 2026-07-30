from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError as PydanticValidationError
from shapely.geometry import MultiPolygon
from shapely.geometry import Polygon as ShapelyPolygon

from app.models.schemas import Coordinate, Polygon
from app.utils.geometry import (
    build_shapely_polygon,
    compute_area_km2,
    get_bounding_box,
    polygon_centroid,
    polygon_to_geojson_feature,
)


class TestBuildShapelyPolygon:
    """Tests para :func:`build_shapely_polygon`."""

    def test_valid_polygon_returns_shapely_object(self, simple_polygon: Polygon) -> None:
        result = build_shapely_polygon(simple_polygon)
        assert isinstance(result, ShapelyPolygon)
        assert result.is_valid
        assert not result.is_empty

    def test_not_valid_polygon_returns_shapely_object(self) -> None:
        not_valid_poly = Polygon(
            coordinates=[
                Coordinate(lng=-77.10, lat=-12.10),
                Coordinate(lng=-77.00, lat=-12.10),
                Coordinate(lng=-77.10, lat=-12.00),
                Coordinate(lng=-77.00, lat=-12.00),
            ]
        )
        result = build_shapely_polygon(not_valid_poly)
        assert isinstance(result, (ShapelyPolygon, MultiPolygon))
        assert result.is_valid
        assert not result.is_empty

    def test_ring_is_automatically_closed(self, simple_polygon: Polygon) -> None:
        result = build_shapely_polygon(simple_polygon)
        coords = list(result.exterior.coords)
        assert coords[0] == coords[-1], "El anillo debe estar cerrado."

    def test_degenerate_polygon_rejected_by_pydantic(self) -> None:
        """Pydantic rechaza polígonos con todos los vértices idénticos."""
        with pytest.raises(PydanticValidationError, match="idénticos"):
            Polygon(
                coordinates=[
                    Coordinate(lng=-77.0, lat=-12.0),
                    Coordinate(lng=-77.0, lat=-12.0),
                    Coordinate(lng=-77.0, lat=-12.0),
                ]
            )


class TestComputeAreaKm2:
    """Tests para :func:`compute_area_km2`."""

    def test_nonzero_area(self, simple_polygon: Polygon) -> None:
        poly = build_shapely_polygon(simple_polygon)
        area = compute_area_km2(poly)
        assert area > 0.0, "El área debe ser positiva."

    def test_area_in_expected_range(self, simple_polygon: Polygon) -> None:
        poly = build_shapely_polygon(simple_polygon)
        area = compute_area_km2(poly)
        assert 20.0 < area < 40.0, f"Área inesperada: {area} km²"

    def test_larger_polygon_has_larger_area(self) -> None:
        small = Polygon(
            coordinates=[
                Coordinate(lng=-77.01, lat=-12.01),
                Coordinate(lng=-77.00, lat=-12.01),
                Coordinate(lng=-77.00, lat=-12.00),
                Coordinate(lng=-77.01, lat=-12.00),
            ]
        )
        large = Polygon(
            coordinates=[
                Coordinate(lng=-77.10, lat=-12.10),
                Coordinate(lng=-77.00, lat=-12.10),
                Coordinate(lng=-77.00, lat=-12.00),
                Coordinate(lng=-77.10, lat=-12.00),
            ]
        )
        small_area = compute_area_km2(build_shapely_polygon(small))
        large_area = compute_area_km2(build_shapely_polygon(large))
        assert large_area > small_area


class TestGetBoundingBox:
    """Tests para :func:`get_bounding_box`."""

    def test_returns_four_floats(self, simple_polygon: Polygon) -> None:
        poly = build_shapely_polygon(simple_polygon)
        bbox = get_bounding_box(poly)
        assert len(bbox) == 4
        assert all(isinstance(v, float) for v in bbox)

    def test_min_lt_max(self, simple_polygon: Polygon) -> None:
        poly = build_shapely_polygon(simple_polygon)
        min_x, min_y, max_x, max_y = get_bounding_box(poly)
        assert min_x < max_x
        assert min_y < max_y


class TestPolygonCentroid:
    """Tests para :func:`polygon_centroid`."""

    def test_centroid_inside_polygon(self, simple_polygon: Polygon) -> None:
        poly = build_shapely_polygon(simple_polygon)
        lng, lat = polygon_centroid(poly)
        min_x, min_y, max_x, max_y = get_bounding_box(poly)
        assert min_x <= lng <= max_x
        assert min_y <= lat <= max_y


class TestPolygonToGeoJSON:
    """Tests para :func:`polygon_to_geojson_feature`."""

    def test_returns_feature_dict(self, simple_polygon: Polygon, tmp_path: Path) -> None:
        poly = build_shapely_polygon(simple_polygon)
        out = tmp_path / "test_polygon.geojson"
        feature = polygon_to_geojson_feature(poly, out)
        assert feature["type"] == "Feature"
        assert "geometry" in feature
        assert feature["geometry"]["type"] == "Polygon"

    def test_geometry_has_coordinates(self, simple_polygon: Polygon, tmp_path: Path) -> None:
        poly = build_shapely_polygon(simple_polygon)
        out = tmp_path / "test_polygon.geojson"
        feature = polygon_to_geojson_feature(poly, out)
        coords = feature["geometry"]["coordinates"]
        assert len(coords) > 0
        assert len(coords[0]) >= 4  # anillo cerrado
