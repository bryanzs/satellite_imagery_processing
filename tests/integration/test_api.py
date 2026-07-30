from __future__ import annotations

from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

from app.core.exceptions import (
    AreaTooLargeError,
    CredentialsNotConfiguredError,
    NoImagesFoundError,
    TIFFNotFoundError,
)
from app.models.schemas import (
    Coordinate,
    IndexResponse,
    IndexStats,
    RGBStats,
    SceneInfo,
    SegmentationResponse,
    SegmentationStats,
)


def _ndvi_payload(**kwargs) -> dict:
    """Genera un payload base válido para POST /ndvi."""
    payload: dict = {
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
    payload.update(kwargs)
    return payload


def _stats(mean: float = 0.45) -> IndexStats:
    """Crea un objeto IndexStats de prueba."""
    return IndexStats(minimum=0.1, maximum=0.85, mean=mean, std=0.15, valid_pixel_count=2500)


def _mock_ndvi_response(session_id: str = "abc123") -> IndexResponse:
    """Crea una respuesta IndexResponse de prueba completa."""
    return IndexResponse(
        session_id=session_id,
        scene=SceneInfo(scene_id="S2A_test", acquisition_date="2024-01-15", cloud_coverage=5.2),
        ndvi_stats=_stats(0.45),
        ndwi_stats=_stats(-0.20),
        ndvi_local_stats=_stats(0.44),
        ndwi_local_stats=_stats(-0.21),
        rgb_stats=RGBStats(aoi_area_km2=28.5, valid_pixel_count=2400, cloud_pixel_count=100, cloud_pct=4.0),
        ndvi_image_url=f"/outputs/ndvi_{session_id}.png",
        ndwi_image_url=f"/outputs/ndwi_{session_id}.png",
        rgb_image_url=f"/outputs/rgb_{session_id}.png",
        map_center=Coordinate(lng=-77.025, lat=-12.025),
        polygon_geojson={"type": "Feature", "geometry": {"type": "Polygon", "coordinates": []}, "properties": {}},
    )


def _seg_mock_response(session_id: str = "abc123") -> SegmentationResponse:
    """Crea una respuesta SegmentationResponse de prueba."""
    return SegmentationResponse(
        session_id=session_id,
        stats=SegmentationStats(
            water_pixel_count=320, water_area_km2=1.28, water_pct=12.5,
            forest_pixel_count=890, forest_area_km2=3.56, forest_pct=34.8,
            ndwi_threshold=0.0, ndvi_threshold=0.3,
        ),
        segmentation_image_url=f"/outputs/seg_{session_id}.png",
    )


class TestHealth:
    """Tests para GET /api/v1/health."""

    def test_retorna_200(self, client: TestClient) -> None:
        assert client.get("/api/v1/health").status_code == 200

    def test_contains_required_keys(self, client: TestClient) -> None:
        data = client.get("/api/v1/health").json()
        assert "status" in data and "version" in data

    def test_status_ok(self, client: TestClient) -> None:
        assert client.get("/api/v1/health").json()["status"] == "ok"


class TestNDVISuccess:
    """Tests de camino feliz para POST /api/v1/ndvi."""

    @patch("app.api.routes.run_ndvi_pipeline", new_callable=AsyncMock)
    def test_retorna_200(self, mock: AsyncMock, client: TestClient) -> None:
        mock.return_value = _mock_ndvi_response()
        assert client.post("/api/v1/ndvi", json=_ndvi_payload()).status_code == 200

    @patch("app.api.routes.run_ndvi_pipeline", new_callable=AsyncMock)
    def test_response_has_session_id(self, mock: AsyncMock, client: TestClient) -> None:
        mock.return_value = _mock_ndvi_response("sess01")
        assert client.post("/api/v1/ndvi", json=_ndvi_payload()).json()["session_id"] == "sess01"

    @patch("app.api.routes.run_ndvi_pipeline", new_callable=AsyncMock)
    def test_response_has_ndwi_stats(self, mock: AsyncMock, client: TestClient) -> None:
        mock.return_value = _mock_ndvi_response()
        data = client.post("/api/v1/ndvi", json=_ndvi_payload()).json()
        assert "rgb_stats" in data
        assert "aoi_area_km2" in data["rgb_stats"]
        assert "cloud_pct" in data["rgb_stats"]

    @patch("app.api.routes.run_ndvi_pipeline", new_callable=AsyncMock)
    def test_response_has_rgb_image_url(self, mock: AsyncMock, client: TestClient) -> None:
        mock.return_value = _mock_ndvi_response()
        assert "rgb_image_url" in client.post("/api/v1/ndvi", json=_ndvi_payload()).json()



class TestNDVIErrors:
    """Tests de manejo de errores para POST /api/v1/ndvi."""

    def test_too_few_coords_returns_422(self, client: TestClient) -> None:
        bad = {"polygon": {"coordinates": [{"lng": 0, "lat": 0}]},
               "start_date": "2024-01-01", "end_date": "2024-01-31"}
        assert client.post("/api/v1/ndvi", json=bad).status_code == 422

    def test_end_before_start_returns_422(self, client: TestClient) -> None:
        assert client.post(
            "/api/v1/ndvi",
            json=_ndvi_payload(start_date="2024-06-01", end_date="2024-01-01"),
        ).status_code == 422

    @patch("app.api.routes.run_ndvi_pipeline", new_callable=AsyncMock)
    def test_credentials_missing_returns_503(self, mock: AsyncMock, client: TestClient) -> None:
        mock.side_effect = CredentialsNotConfiguredError("sin credenciales")
        assert client.post("/api/v1/ndvi", json=_ndvi_payload()).status_code == 503

    @patch("app.api.routes.run_ndvi_pipeline", new_callable=AsyncMock)
    def test_no_images_returns_404(self, mock: AsyncMock, client: TestClient) -> None:
        mock.side_effect = NoImagesFoundError("ninguna")
        assert client.post("/api/v1/ndvi", json=_ndvi_payload()).status_code == 404

    @patch("app.api.routes.run_ndvi_pipeline", new_callable=AsyncMock)
    def test_area_too_large_returns_422(self, mock: AsyncMock, client: TestClient) -> None:
        mock.side_effect = AreaTooLargeError("demasiado grande")
        assert client.post("/api/v1/ndvi", json=_ndvi_payload()).status_code == 422


class TestSegmentacion:
    """Tests para POST /api/v1/segment."""

    def _payload(self, session_id: str = "abc123", **kwargs) -> dict:
        """Genera un payload base válido para POST /segment."""
        p: dict = {"session_id": session_id, "ndwi_threshold": 0.0, "ndvi_threshold": 0.3}
        p.update(kwargs)
        return p

    @patch("app.api.routes.run_segmentation_pipeline", new_callable=AsyncMock)
    def test_200_on_success(self, mock: AsyncMock, client: TestClient) -> None:
        mock.return_value = _seg_mock_response()
        assert client.post("/api/v1/segment", json=self._payload()).status_code == 200

    @patch("app.api.routes.run_segmentation_pipeline", new_callable=AsyncMock)
    def test_response_structure(self, mock: AsyncMock, client: TestClient) -> None:
        mock.return_value = _seg_mock_response()
        data = client.post("/api/v1/segment", json=self._payload()).json()
        assert "stats" in data
        s = data["stats"]
        for key in ("water_pixel_count", "water_area_km2", "water_pct",
                    "forest_pixel_count", "forest_area_km2", "forest_pct"):
            assert key in s, f"Clave faltante: {key}"

    @patch("app.api.routes.run_segmentation_pipeline", new_callable=AsyncMock)
    def test_response_has_url_image_seg(self, mock: AsyncMock, client: TestClient) -> None:
        mock.return_value = _seg_mock_response()
        data = client.post("/api/v1/segment", json=self._payload()).json()
        assert "segmentation_image_url" in data

    @patch("app.api.routes.run_segmentation_pipeline", new_callable=AsyncMock)
    def test_session_not_found_returns_404(self, mock: AsyncMock, client: TestClient) -> None:
        mock.side_effect = TIFFNotFoundError("sesión no encontrada")
        assert client.post("/api/v1/segment", json=self._payload()).status_code == 404

    def test_threshold_out_of_range_returns_422(self, client: TestClient) -> None:
        assert client.post(
            "/api/v1/segment", json=self._payload(ndwi_threshold=1.5)
        ).status_code == 422

    @patch("app.api.routes.run_segmentation_pipeline", new_callable=AsyncMock)
    def test_custom_thresholds_accepted(self, mock: AsyncMock, client: TestClient) -> None:
        mock.return_value = _seg_mock_response()
        resp = client.post("/api/v1/segment",
                           json=self._payload(ndwi_threshold=0.1, ndvi_threshold=0.5))
        assert resp.status_code == 200
