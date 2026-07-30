from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
import rasterio
from numpy.typing import NDArray

from app.models.schemas import Coordinate, Polygon
from app.services.sentinel_service import save_geotiff
from app.utils.geometry import build_shapely_polygon


@pytest.fixture
def valid_poly():
    return build_shapely_polygon(Polygon(
        coordinates=[
            Coordinate(lng=-77.05, lat=-12.05),
            Coordinate(lng=-77.00, lat=-12.05),
            Coordinate(lng=-77.00, lat=-12.00),
            Coordinate(lng=-77.05, lat=-12.00),
        ]
    ))


def _make_band_array(
    rows: int = 30,
    cols: int = 30,
    *,
    cloud_rows: int = 0,
) -> NDArray[np.floating]:
    """Genera un array sintético (rows, cols, 5) con bandas aleatorias.

    Args:
        rows:       Número de filas.
        cols:       Número de columnas.
        cloud_rows: Cuántas filas marcar como nube (CLM=1) desde arriba.

    Returns:
        Array float32 ``(rows, cols, 5)`` en orden B02 B03 B04 B08 CLM.
    """
    rng = np.random.default_rng(42)
    blue  = rng.uniform(0.03, 0.12, (rows, cols)).astype(np.float32)
    green = rng.uniform(0.05, 0.18, (rows, cols)).astype(np.float32)
    red   = rng.uniform(0.05, 0.22, (rows, cols)).astype(np.float32)
    nir   = rng.uniform(0.20, 0.55, (rows, cols)).astype(np.float32)
    clm   = np.zeros((rows, cols), dtype=np.float32)
    if cloud_rows > 0:
        clm[:cloud_rows, :] = 1.0
    return np.stack([blue, green, red, nir, clm], axis=-1)


class TestSaveGeotiff:
    """Tests para :func:`save_geotiff`."""

    def test_creates_file(self, tmp_path: Path, valid_poly) -> None:
        """Debe crear el archivo GeoTIFF en la ruta indicada."""
        arr = _make_band_array()
        out = tmp_path / "output.tif"
        result = save_geotiff(arr, valid_poly, out)
        assert result.exists()

    def test_returns_absolute_path(self, tmp_path: Path, valid_poly) -> None:
        """Debe retornar la ruta absoluta del archivo creado."""
        arr = _make_band_array()
        out = tmp_path / "output.tif"
        result = save_geotiff(arr, valid_poly, out)
        assert result.is_absolute()

    def test_output_has_four_bands(self, tmp_path: Path, valid_poly) -> None:
        """El GeoTIFF debe tener 4 bandas (CLM excluida del archivo)."""
        arr = _make_band_array()
        out = tmp_path / "output.tif"
        save_geotiff(arr, valid_poly, out)
        with rasterio.open(out) as src:
            # El array tiene 5 canales, pero CLM se descarta -> 4 bandas en disco
            assert src.count == 4

    def test_output_crs_is_wgs84(self, tmp_path: Path, valid_poly) -> None:
        """El GeoTIFF debe estar en EPSG:4326 (WGS-84)."""
        arr = _make_band_array()
        out = tmp_path / "output.tif"
        save_geotiff(arr, valid_poly, out)
        with rasterio.open(out) as src:
            assert src.crs.to_epsg() == 4326

    def test_nodata_value_is_minus_9999(self, tmp_path: Path, valid_poly) -> None:
        """El valor nodata del archivo debe ser -9999.0 por defecto."""
        arr = _make_band_array()
        out = tmp_path / "output.tif"
        save_geotiff(arr, valid_poly, out)
        with rasterio.open(out) as src:
            assert src.nodata == -9999.0

    def test_custom_nodata_value(self, tmp_path: Path, valid_poly) -> None:
        """Debe respetar el valor nodata personalizado pasado como argumento."""
        arr = _make_band_array()
        out = tmp_path / "custom_nodata.tif"
        save_geotiff(arr, valid_poly, out, nodata=-1.0)
        with rasterio.open(out) as src:
            assert src.nodata == -1.0

    def test_cloud_pixels_receive_nodata(self, tmp_path: Path, valid_poly) -> None:
        """Los píxeles marcados como nube (CLM=1) deben tener nodata=-9999 en el TIFF."""
        arr = _make_band_array(cloud_rows=5)
        out = tmp_path / "cloud.tif"
        save_geotiff(arr, valid_poly, out)
        with rasterio.open(out) as src:
            band1 = src.read(1)  # B02
        # Las primeras 5 filas deben ser nodata
        assert np.all(band1[:5, :] == -9999.0)

    def test_clear_pixels_preserve_reflectance(self, tmp_path: Path, valid_poly) -> None:
        """Los píxeles despejados (CLM=0) deben conservar sus valores de reflectancia."""
        arr = _make_band_array(cloud_rows=5)
        original_red = arr[5:, :, 2].copy()  # canal B04 (Red), filas sin nube
        out = tmp_path / "clear.tif"
        save_geotiff(arr, valid_poly, out)
        with rasterio.open(out) as src:
            band3 = src.read(3)  # banda 3 en rasterio = B04 (Red)
        np.testing.assert_array_almost_equal(band3[5:, :], original_red, decimal=5)

    def test_spatial_dimensions_match_array(self, tmp_path: Path, valid_poly) -> None:
        """Las dimensiones del raster deben coincidir con las del array de entrada."""
        rows, cols = 25, 40
        arr = _make_band_array(rows=rows, cols=cols)
        out = tmp_path / "dims.tif"
        save_geotiff(arr, valid_poly, out)
        with rasterio.open(out) as src:
            assert src.height == rows
            assert src.width == cols

    def test_transform_covers_polygon_bbox(self, tmp_path: Path, valid_poly) -> None:
        """La transformación afín debe cubrir el bounding box del polígono."""
        arr = _make_band_array()
        out = tmp_path / "transform.tif"
        save_geotiff(arr, valid_poly, out)
        with rasterio.open(out) as src:
            bounds = src.bounds
        assert bounds.left   == pytest.approx(-77.05, abs=0.001)
        assert bounds.bottom == pytest.approx(-12.05, abs=0.001)
        assert bounds.right  == pytest.approx(-77.00, abs=0.001)
        assert bounds.top    == pytest.approx(-12.00, abs=0.001)

    def test_dtype_is_float32(self, tmp_path: Path, valid_poly) -> None:
        """El tipo de dato del GeoTIFF debe ser float32."""
        arr = _make_band_array()
        out = tmp_path / "dtype.tif"
        save_geotiff(arr, valid_poly, out)
        with rasterio.open(out) as src:
            assert src.dtypes[0] == "float32"

    def test_creates_parent_directories(self, tmp_path: Path, valid_poly) -> None:
        """Debe crear los directorios padre si no existen."""
        arr = _make_band_array()
        out = tmp_path / "deep" / "nested" / "output.tif"
        save_geotiff(arr, valid_poly, out)
        assert out.exists()

    def test_all_cloud_array_all_nodata(self, tmp_path: Path, valid_poly) -> None:
        """Con CLM=1 en todos los píxeles, todas las bandas deben ser nodata."""
        arr = _make_band_array(cloud_rows=30)  # todas las filas son nube
        out = tmp_path / "allcloud.tif"
        save_geotiff(arr, valid_poly, out)
        with rasterio.open(out) as src:
            for i in range(1, 5):
                band = src.read(i)
                assert np.all(band == -9999.0), f"Banda {i} tiene valores distintos de nodata"
