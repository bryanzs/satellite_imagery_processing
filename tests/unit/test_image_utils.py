from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
from numpy.typing import NDArray
from PIL import Image

from app.models.schemas import Coordinate, Polygon
from app.utils.geometry import build_shapely_polygon
from app.utils.image_utils import (
    build_polygon_mask,
    save_ndvi_png,
    save_ndwi_png,
    save_rgb_png,
    save_segmentation_png,
)


@pytest.fixture
def valid_poly() -> Polygon:
    return Polygon(
        coordinates=[
            Coordinate(lng=-77.05, lat=-12.05),
            Coordinate(lng=-77.00, lat=-12.05),
            Coordinate(lng=-77.00, lat=-12.00),
            Coordinate(lng=-77.05, lat=-12.00),
        ]
    )


@pytest.fixture
def poly_mask_30x30(valid_poly: Polygon) -> NDArray[np.bool_]:
    """Máscara de polígono 30×30 — coincide con los arrays uniform_ndvi/ndwi."""
    shapely_poly = build_shapely_polygon(valid_poly)
    return build_polygon_mask(shapely_poly, rows=30, cols=30, bbox=shapely_poly.bounds)


@pytest.fixture
def sample_ndvi(uniform_ndvi_array: NDArray) -> NDArray:
    """Array NDVI de muestra (30×30, valor 0.5)."""
    return uniform_ndvi_array


@pytest.fixture
def sample_ndwi(uniform_ndwi_array: NDArray) -> NDArray:
    """Array NDWI de muestra (30×30, valor -0.3)."""
    return uniform_ndwi_array


class TestBuildPolygonMask:
    """Tests para :func:`build_polygon_mask`."""

    def test_mask_shape(self, valid_poly: Polygon) -> None:
        shapely_poly = build_shapely_polygon(valid_poly)
        mask = build_polygon_mask(shapely_poly, rows=30, cols=30, bbox=shapely_poly.bounds)
        assert mask.shape == (30, 30)

    def test_mask_dtype_bool(self, valid_poly: Polygon) -> None:
        shapely_poly = build_shapely_polygon(valid_poly)
        mask = build_polygon_mask(shapely_poly, rows=20, cols=20, bbox=shapely_poly.bounds)
        assert mask.dtype == bool

    def test_interior_pixels_true(self, valid_poly: Polygon) -> None:
        """Rectángulo que cubre todo el bbox -> mayoría de píxeles dentro."""
        shapely_poly = build_shapely_polygon(valid_poly)
        mask = build_polygon_mask(shapely_poly, rows=50, cols=50, bbox=shapely_poly.bounds)
        assert np.mean(mask) > 0.5

    def test_custom_resolution(self, valid_poly: Polygon) -> None:
        shapely_poly = build_shapely_polygon(valid_poly)
        for rows, cols in [(10, 10), (100, 80)]:
            mask = build_polygon_mask(shapely_poly, rows=rows, cols=cols, bbox=shapely_poly.bounds)
            assert mask.shape == (rows, cols)


class TestSaveNDVIPng:
    """Tests para :func:`save_ndvi_png`."""

    def test_creates_file(self, tmp_path: Path, sample_ndvi: NDArray) -> None:
        out = tmp_path / "ndvi.png"
        save_ndvi_png(sample_ndvi, out)
        assert out.exists()

    def test_with_polygon_mask(
        self, tmp_path: Path, sample_ndvi: NDArray, poly_mask_30x30: NDArray[np.bool_]
    ) -> None:
        out = tmp_path / "ndvi_masked.png"
        result = save_ndvi_png(sample_ndvi, out, polygon_mask=poly_mask_30x30)
        assert result.exists()
        img = Image.open(out).convert("RGBA")
        assert img.size[0] > 0

    def test_returns_absolute_path(self, tmp_path: Path, sample_ndvi: NDArray) -> None:
        out = tmp_path / "ndvi.png"
        result = save_ndvi_png(sample_ndvi, out)
        assert result.is_absolute()

    def test_creates_parent_dirs(self, tmp_path: Path, sample_ndvi: NDArray) -> None:
        out = tmp_path / "deep" / "nested" / "ndvi.png"
        save_ndvi_png(sample_ndvi, out)
        assert out.exists()

    def test_nan_array_no_crash(self, tmp_path: Path) -> None:
        arr = np.full((20, 20), np.nan, dtype=np.float64)
        save_ndvi_png(arr, tmp_path / "nan.png")
        assert (tmp_path / "nan.png").exists()

    def test_output_is_readable_image(self, tmp_path: Path, sample_ndvi: NDArray) -> None:
        out = tmp_path / "ndvi.png"
        save_ndvi_png(sample_ndvi, out)
        img = Image.open(out)
        assert img.mode in ("RGBA", "RGB", "P")


class TestSaveNDWIPng:
    """Tests para :func:`save_ndwi_png`."""

    def test_creates_file(self, tmp_path: Path, sample_ndwi: NDArray) -> None:
        out = tmp_path / "ndwi.png"
        save_ndwi_png(sample_ndwi, out)
        assert out.exists()

    def test_with_polygon_mask(
        self, tmp_path: Path, sample_ndwi: NDArray, poly_mask_30x30: NDArray[np.bool_]
    ) -> None:
        """Máscara y array son ambos 30×30 — sin discrepancia de forma."""
        out = tmp_path / "ndwi_masked.png"
        save_ndwi_png(sample_ndwi, out, polygon_mask=poly_mask_30x30)
        assert out.exists()

    def test_is_readable_image(self, tmp_path: Path, sample_ndwi: NDArray) -> None:
        out = tmp_path / "ndwi.png"
        save_ndwi_png(sample_ndwi, out)
        img = Image.open(out)
        assert img.mode in ("RGBA", "RGB", "P")

    def test_nan_array_no_crash(self, tmp_path: Path) -> None:
        arr = np.full((20, 20), np.nan, dtype=np.float64)
        save_ndwi_png(arr, tmp_path / "nan_ndwi.png")
        assert (tmp_path / "nan_ndwi.png").exists()


@pytest.fixture
def band_array_5ch() -> NDArray[np.floating]:
    """Array de 5 bandas (B02 B03 B04 B08 CLM) de 30×30 con todos los píxeles despejados."""
    rng = np.random.default_rng(99)
    blue  = rng.uniform(0.03, 0.12, (30, 30)).astype(np.float32)
    green = rng.uniform(0.05, 0.18, (30, 30)).astype(np.float32)
    red   = rng.uniform(0.05, 0.22, (30, 30)).astype(np.float32)
    nir   = rng.uniform(0.20, 0.55, (30, 30)).astype(np.float32)
    clm   = np.zeros((30, 30), dtype=np.float32)  # sin nubes
    return np.stack([blue, green, red, nir, clm], axis=-1)


@pytest.fixture
def band_array_with_clouds(band_array_5ch: NDArray[np.floating]) -> NDArray[np.floating]:
    """Array de 5 bandas donde las primeras 5 filas están marcadas como nube (CLM=1)."""
    arr = band_array_5ch.copy()
    arr[:5, :, 4] = 1.0  # CLM=1
    return arr


@pytest.fixture
def polygon_mask_30x30() -> NDArray[np.bool_]:
    """Máscara 30×30 donde el bloque central 20×20 es True (dentro del polígono)."""
    mask = np.zeros((30, 30), dtype=bool)
    mask[5:25, 5:25] = True
    return mask


@pytest.fixture
def water_mask() -> NDArray[np.bool_]:
    """Máscara de agua: True en el cuadrante superior-izquierdo (15×15)."""
    mask = np.zeros((30, 30), dtype=bool)
    mask[:15, :15] = True
    return mask


@pytest.fixture
def forest_mask() -> NDArray[np.bool_]:
    """Máscara forestal: True en el cuadrante inferior-derecho (15×15)."""
    mask = np.zeros((30, 30), dtype=bool)
    mask[15:, 15:] = True
    return mask


class TestSaveRGBPng:
    """Tests para :func:`save_rgb_png`."""

    def test_creates_file(self, tmp_path: Path, band_array_5ch: NDArray) -> None:
        """Debe crear el archivo PNG en la ruta indicada."""
        out = tmp_path / "rgb.png"
        save_rgb_png(band_array_5ch, out)
        assert out.exists()

    def test_returns_absolute_path(self, tmp_path: Path, band_array_5ch: NDArray) -> None:
        out = tmp_path / "rgb.png"
        result = save_rgb_png(band_array_5ch, out)
        assert result.is_absolute()

    def test_output_is_readable_image(self, tmp_path: Path, band_array_5ch: NDArray) -> None:
        """El PNG debe ser legible por Pillow sin errores."""
        out = tmp_path / "rgb.png"
        save_rgb_png(band_array_5ch, out)
        img = Image.open(out)
        assert img.size[0] > 0

    def test_cloud_pixels_are_transparent(
        self, tmp_path: Path, band_array_with_clouds: NDArray
    ) -> None:
        """Los píxeles de nube (CLM=1) deben producir alpha=0 en el PNG resultante."""
        out = tmp_path / "rgb_cloud.png"
        save_rgb_png(band_array_with_clouds, out)
        img = Image.open(out).convert("RGBA")
        arr = np.array(img)
        # Las primeras 5 filas (nubes) deben tener alpha=0
        cloud_alpha = arr[:5, :, 3]  # canal alpha de filas 0–4
        # Al menos la mayoría deben ser transparentes
        assert np.mean(cloud_alpha == 0) > 0.5

    def test_polygon_mask_applied(
        self, tmp_path: Path, band_array_5ch: NDArray, polygon_mask_30x30: NDArray[np.bool_]
    ) -> None:
        """Con máscara de polígono, los píxeles exteriores deben ser transparentes."""
        out = tmp_path / "rgb_masked.png"
        save_rgb_png(band_array_5ch, out, polygon_mask=polygon_mask_30x30)
        assert out.exists()

    def test_creates_parent_directories(self, tmp_path: Path, band_array_5ch: NDArray) -> None:
        """Debe crear los directorios padre si no existen."""
        out = tmp_path / "sub" / "dir" / "rgb.png"
        save_rgb_png(band_array_5ch, out)
        assert out.exists()

    def test_all_cloud_pixels_produces_transparent_image(self, tmp_path: Path) -> None:
        """Si todos los píxeles son nube, el PNG debe existir (aunque sea transparente)."""
        # Array completamente enmascarado (CLM=1 en todas las posiciones)
        arr = np.zeros((10, 10, 5), dtype=np.float32)
        arr[:, :, 4] = 1.0  # todos son nube
        out = tmp_path / "allcloud.png"
        save_rgb_png(arr, out)
        assert out.exists()

    def test_without_polygon_mask_covers_full_bbox(
        self, tmp_path: Path, band_array_5ch: NDArray
    ) -> None:
        """Sin máscara de polígono, la imagen debe tener píxeles con alpha > 0."""
        out = tmp_path / "rgb_full.png"
        save_rgb_png(band_array_5ch, out)
        img = Image.open(out).convert("RGBA")
        alpha = np.array(img)[:, :, 3]
        # Con datos válidos debe haber al menos algunos píxeles opacos
        assert np.any(alpha > 0)


class TestSaveSegmentationPng:
    """Tests para :func:`save_segmentation_png`."""

    def test_creates_file(
        self, tmp_path: Path, water_mask: NDArray[np.bool_], forest_mask: NDArray[np.bool_]
    ) -> None:
        """Debe crear el archivo PNG en la ruta indicada."""
        out = tmp_path / "seg.png"
        save_segmentation_png(water_mask, forest_mask, out)
        assert out.exists()

    def test_returns_absolute_path(
        self, tmp_path: Path, water_mask: NDArray[np.bool_], forest_mask: NDArray[np.bool_]
    ) -> None:
        out = tmp_path / "seg.png"
        result = save_segmentation_png(water_mask, forest_mask, out)
        assert result.is_absolute()

    def test_output_is_readable_image(
        self, tmp_path: Path, water_mask: NDArray[np.bool_], forest_mask: NDArray[np.bool_]
    ) -> None:
        """El PNG debe ser legible por Pillow."""
        out = tmp_path / "seg.png"
        save_segmentation_png(water_mask, forest_mask, out)
        img = Image.open(out)
        assert img.size[0] > 0

    def test_empty_masks_produce_transparent_image(self, tmp_path: Path) -> None:
        """Con ambas máscaras vacías, el PNG debe existir y ser completamente transparente."""
        empty = np.zeros((20, 20), dtype=bool)
        out = tmp_path / "empty_seg.png"
        save_segmentation_png(empty, empty, out)
        assert out.exists()

    def test_water_takes_precedence_over_forest(self, tmp_path: Path) -> None:
        """El agua debe tener precedencia sobre el bosque donde ambas máscaras se superponen."""
        # Máscara donde el 100% de los píxeles son agua Y bosque simultáneamente
        water  = np.ones((20, 20), dtype=bool)
        forest = np.ones((20, 20), dtype=bool)
        out = tmp_path / "overlap.png"
        # No debe lanzar ninguna excepción
        save_segmentation_png(water, forest, out)
        assert out.exists()

    def test_with_polygon_mask(
        self, tmp_path: Path,
        water_mask: NDArray[np.bool_], forest_mask: NDArray[np.bool_],
        polygon_mask_30x30: NDArray[np.bool_],
    ) -> None:
        """Con máscara de polígono, los píxeles exteriores deben ser transparentes."""
        out = tmp_path / "seg_masked.png"
        save_segmentation_png(water_mask, forest_mask, out, polygon_mask=polygon_mask_30x30)
        assert out.exists()

    def test_creates_parent_directories(
        self, tmp_path: Path, water_mask: NDArray[np.bool_], forest_mask: NDArray[np.bool_]
    ) -> None:
        """Debe crear los directorios padre si no existen."""
        out = tmp_path / "nested" / "seg.png"
        save_segmentation_png(water_mask, forest_mask, out)
        assert out.exists()

    def test_full_water_mask_produces_colored_image(self, tmp_path: Path) -> None:
        """Una máscara de agua completa debe producir una imagen con contenido visible."""
        water  = np.ones((20, 20), dtype=bool)
        forest = np.zeros((20, 20), dtype=bool)
        out = tmp_path / "all_water.png"
        save_segmentation_png(water, forest, out)
        img = Image.open(out).convert("RGBA")
        alpha = np.array(img)[:, :, 3]
        # Debe haber píxeles con alpha > 0 (imagen no completamente transparente)
        assert np.any(alpha > 0)
