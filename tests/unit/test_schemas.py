from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.models.schemas import Coordinate, IndexRequest, Polygon


class TestCoordinate:
    """Tests para :class:`Coordinate`."""

    def test_valid_coordinate(self) -> None:
        c = Coordinate(lng=-77.0, lat=-12.0)
        assert c.lng == -77.0
        assert c.lat == -12.0

    def test_longitude_out_of_range(self) -> None:
        with pytest.raises(ValidationError):
            Coordinate(lng=200.0, lat=0.0)

    def test_latitude_out_of_range(self) -> None:
        with pytest.raises(ValidationError):
            Coordinate(lng=0.0, lat=-95.0)


class TestPolygon:
    """Tests para :class:`Polygon`."""

    def test_fewer_than_three_coordinates_rejected(self) -> None:
        with pytest.raises(ValidationError):
            Polygon(coordinates=[Coordinate(lng=0, lat=0), Coordinate(lng=1, lat=1)])

    def test_ring_is_closed_on_export(self) -> None:
        poly = Polygon(
            coordinates=[
                Coordinate(lng=0, lat=0),
                Coordinate(lng=1, lat=0),
                Coordinate(lng=1, lat=1),
            ]
        )
        coords = poly.to_wgs84_list()
        assert coords[0] == coords[-1]

    def test_already_closed_ring_not_duplicated(self) -> None:
        poly = Polygon(
            coordinates=[
                Coordinate(lng=0, lat=0),
                Coordinate(lng=1, lat=0),
                Coordinate(lng=1, lat=1),
                Coordinate(lng=0, lat=0),  # ya cerrado
            ]
        )
        coords = poly.to_wgs84_list()
        assert coords.count(coords[0]) == 2  # solo primero y último


class TestIndexRequest:
    """Tests para :class:`IndexRequest`."""

    def _base_payload(self) -> dict:
        return {
            "polygon": {
                "coordinates": [
                    {"lng": -77.05, "lat": -12.05},
                    {"lng": -77.00, "lat": -12.05},
                    {"lng": -77.00, "lat": -12.00},
                    {"lng": -77.05, "lat": -12.00},
                ]
            },
            "start_date": "2024-01-01",
            "end_date": "2024-01-31",
        }

    def test_valid_request_parses(self) -> None:
        req = IndexRequest(**self._base_payload())
        assert req.start_date == "2024-01-01"
        assert req.max_cloud_coverage is None  # opcional, no provisto

    def test_end_before_start_rejected(self) -> None:
        payload = self._base_payload()
        payload["end_date"] = "2023-12-31"
        with pytest.raises(ValidationError, match="end_date"):
            IndexRequest(**payload)

    def test_invalid_date_format_rejected(self) -> None:
        payload = self._base_payload()
        payload["start_date"] = "01/01/2024"
        with pytest.raises(ValidationError):
            IndexRequest(**payload)

    def test_cloud_coverage_out_of_range_rejected(self) -> None:
        payload = self._base_payload()
        payload["max_cloud_coverage"] = 110.0
        with pytest.raises(ValidationError):
            IndexRequest(**payload)

    def test_optional_cloud_coverage_accepted(self) -> None:
        payload = self._base_payload()
        payload["max_cloud_coverage"] = 35.0
        req = IndexRequest(**payload)
        assert req.max_cloud_coverage == 35.0

    def test_optional_resolution_accepted(self) -> None:
        payload = self._base_payload()
        payload["resolution"] = 20
        req = IndexRequest(**payload)
        assert req.resolution == 20

    def test_resolution_below_minimum_rejected(self) -> None:
        payload = self._base_payload()
        payload["resolution"] = 5
        with pytest.raises(ValidationError):
            IndexRequest(**payload)
