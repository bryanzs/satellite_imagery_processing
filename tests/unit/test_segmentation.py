from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest
import rasterio
from rasterio.crs import CRS
from rasterio.transform import from_bounds

from app.core.config import Settings
from app.core.exceptions import TIFFNotFoundError
from app.models.schemas import SegmentationRequest
from app.services.pipeline import run_segmentation_pipeline


@pytest.fixture
def seg_settings(tmp_path: Path) -> Settings:
    """Settings con directorio de salida temporal."""
    return Settings(
        sentinelhub_client_id="",
        sentinelhub_client_secret="",
        output_dir=tmp_path,
        debug=False,
    )


def _write_raw_tiff(output_dir: Path, session_id: str) -> Path:
    """Escribe un GeoTIFF crudo sintético con 4 bandas en el directorio de salidas.

    Simula el archivo que run_ndvi_pipeline produce en el paso 5.
    Los valores están diseñados para que la segmentación produzca resultados
    predecibles: mitad superior = agua (NDWI alto), mitad inferior = bosque (NDVI alto).
    """
    rows, cols = 20, 20
    transform = from_bounds(-77.05, -12.05, -77.00, -12.00, cols, rows)

    # Banda B02 (Blue): valores bajos
    b02 = np.full((rows, cols), 0.05, dtype=np.float32)
    # Banda B03 (Green): mitad superior alta (favorece NDWI positivo)
    b03 = np.full((rows, cols), 0.05, dtype=np.float32)
    b03[:10, :] = 0.40  # alta reflectancia verde -> NDWI = (G-NIR)/(G+NIR) > 0
    # Banda B04 (Red): valores bajos
    b04 = np.full((rows, cols), 0.05, dtype=np.float32)
    # Banda B08 (NIR): mitad superior baja, mitad inferior alta (favorece NDVI alto abajo)
    b08 = np.full((rows, cols), 0.50, dtype=np.float32)
    b08[:10, :] = 0.05  # NIR bajo en zona de agua

    path = output_dir / f"raw_{session_id}.tif"
    with rasterio.open(
        path, "w",
        driver="GTiff", height=rows, width=cols, count=4,
        dtype=np.float32, crs=CRS.from_epsg(4326),
        transform=transform, nodata=-9999.0,
    ) as dst:
        dst.write(b02, 1)
        dst.write(b03, 2)
        dst.write(b04, 3)
        dst.write(b08, 4)
    return path

def _write_raw_geojson(output_dir: Path, session_id: str) -> Path:
    path = output_dir / f"polygon_{session_id}.geojson"

    geojson_feature = {
        "type": "Feature",
        "geometry": {
            "type": "Polygon",
            "coordinates": [
                [
                    [-77.04, -12.04],
                    [-77.02, -12.03],
                    [-77.01, -12.045],
                    [-77.04, -12.04]
                ]
            ]
        },
        "properties": {}
    }

    with open(path, "w", encoding="utf-8") as f:
        json.dump(geojson_feature, f, ensure_ascii=False, indent=2)

    return path



class TestRunSegmentationPipeline:
    """Tests para :func:`run_segmentation_pipeline`."""

    @pytest.mark.asyncio
    async def test_missing_session_raises_tiff_not_found(
        self, seg_settings: Settings
    ) -> None:
        """Debe lanzar TIFFNotFoundError cuando no existe el GeoTIFF de la sesión."""
        req = SegmentationRequest(
            session_id="nonexistent_session",
            ndwi_threshold=0.0,
            ndvi_threshold=0.3,
        )
        with pytest.raises(TIFFNotFoundError, match="nonexistent_session"):
            await run_segmentation_pipeline(req, seg_settings)

    @pytest.mark.asyncio
    async def test_returns_segmentation_response(
        self, tmp_path: Path, seg_settings: Settings
    ) -> None:
        """Con un GeoTIFF válido debe retornar un SegmentationResponse completo."""
        session_id = "testsession01"
        _write_raw_tiff(tmp_path, session_id)
        _write_raw_geojson(tmp_path, session_id)

        req = SegmentationRequest(
            session_id=session_id,
            ndwi_threshold=0.0,
            ndvi_threshold=0.3,
        )
        result = await run_segmentation_pipeline(req, seg_settings)

        assert result.session_id == session_id
        assert result.stats is not None
        assert result.segmentation_image_url.endswith(".png")

    @pytest.mark.asyncio
    async def test_segmentation_image_created(
        self, tmp_path: Path, seg_settings: Settings
    ) -> None:
        """El PNG de segmentación debe crearse en el directorio de salidas."""
        session_id = "testsession02"
        _write_raw_tiff(tmp_path, session_id)
        _write_raw_geojson(tmp_path, session_id)

        req = SegmentationRequest(
            session_id=session_id,
            ndwi_threshold=0.0,
            ndvi_threshold=0.3,
        )
        result = await run_segmentation_pipeline(req, seg_settings)

        img_filename = result.segmentation_image_url.split("/")[-1]
        assert (tmp_path / img_filename).exists()

    @pytest.mark.asyncio
    async def test_pixel_counts_are_nonnegative(
        self, tmp_path: Path, seg_settings: Settings
    ) -> None:
        """Los conteos de píxeles de agua y bosque no deben ser negativos."""
        session_id = "testsession03"
        _write_raw_tiff(tmp_path, session_id)
        _write_raw_geojson(tmp_path, session_id)

        req = SegmentationRequest(session_id=session_id, ndwi_threshold=0.0, ndvi_threshold=0.3)
        result = await run_segmentation_pipeline(req, seg_settings)

        assert result.stats.water_pixel_count >= 0
        assert result.stats.forest_pixel_count >= 0

    @pytest.mark.asyncio
    async def test_areas_are_nonnegative(
        self, tmp_path: Path, seg_settings: Settings
    ) -> None:
        """Las áreas calculadas no deben ser negativas."""
        session_id = "testsession04"
        _write_raw_tiff(tmp_path, session_id)
        _write_raw_geojson(tmp_path, session_id)

        req = SegmentationRequest(session_id=session_id, ndwi_threshold=0.0, ndvi_threshold=0.3)
        result = await run_segmentation_pipeline(req, seg_settings)

        assert result.stats.water_area_km2 >= 0.0
        assert result.stats.forest_area_km2 >= 0.0

    @pytest.mark.asyncio
    async def test_percentages_between_0_and_100(
        self, tmp_path: Path, seg_settings: Settings
    ) -> None:
        """Los porcentajes de agua y bosque deben estar entre 0% y 100%."""
        session_id = "testsession05"
        _write_raw_tiff(tmp_path, session_id)
        _write_raw_geojson(tmp_path, session_id)

        req = SegmentationRequest(session_id=session_id, ndwi_threshold=0.0, ndvi_threshold=0.3)
        result = await run_segmentation_pipeline(req, seg_settings)

        assert 0.0 <= result.stats.water_pct <= 100.0
        assert 0.0 <= result.stats.forest_pct <= 100.0

    @pytest.mark.asyncio
    async def test_thresholds_preserved_in_response(
        self, tmp_path: Path, seg_settings: Settings
    ) -> None:
        """Los umbrales del request deben reflejarse en el objeto stats de la respuesta."""
        session_id = "testsession06"
        _write_raw_tiff(tmp_path, session_id)
        _write_raw_geojson(tmp_path, session_id)

        req = SegmentationRequest(session_id=session_id, ndwi_threshold=0.15, ndvi_threshold=0.45)
        result = await run_segmentation_pipeline(req, seg_settings)

        assert result.stats.ndwi_threshold == 0.15
        assert result.stats.ndvi_threshold == 0.45

    @pytest.mark.asyncio
    async def test_strict_threshold_produces_fewer_pixels(
        self, tmp_path: Path, seg_settings: Settings
    ) -> None:
        """Un umbral más estricto debe producir igual o menos píxeles clasificados."""
        session_id = "testsession07"
        _write_raw_tiff(tmp_path, session_id)
        _write_raw_geojson(tmp_path, session_id)

        req_loose = SegmentationRequest(session_id=session_id, ndwi_threshold=-0.5, ndvi_threshold=-0.5)
        req_strict = SegmentationRequest(session_id=session_id, ndwi_threshold=0.8,  ndvi_threshold=0.8)

        result_loose  = await run_segmentation_pipeline(req_loose,  seg_settings)
        result_strict = await run_segmentation_pipeline(req_strict, seg_settings)

        assert result_strict.stats.water_pixel_count  <= result_loose.stats.water_pixel_count
        assert result_strict.stats.forest_pixel_count <= result_loose.stats.forest_pixel_count

    @pytest.mark.asyncio
    async def test_very_high_threshold_produces_zero_pixels(
        self, tmp_path: Path, seg_settings: Settings
    ) -> None:
        """Con umbral=1.0, ningún píxel debe clasificarse (NDVI y NDWI nunca alcanzan 1.0)."""
        session_id = "testsession08"
        _write_raw_tiff(tmp_path, session_id)
        _write_raw_geojson(tmp_path, session_id)

        req = SegmentationRequest(session_id=session_id, ndwi_threshold=0.99, ndvi_threshold=0.99)
        result = await run_segmentation_pipeline(req, seg_settings)

        assert result.stats.water_pixel_count == 0
        assert result.stats.forest_pixel_count == 0
