from __future__ import annotations

import numpy as np
import pytest
from numpy.typing import NDArray

from app.core.exceptions import NDVIComputationError, NDWIComputationError
from app.models.schemas import IndexStats
from app.services.indices_service import (
    _stats,
    compute_ndvi_from_array,
    compute_ndwi_from_array,
    ndvi_stats_from_array,
    ndwi_stats_from_array,
)

# Índices de canal (B02=0 B03=1 B04=2 B08=3 CLM=4)
CH_GREEN, CH_RED, CH_NIR = 1, 2, 3


class TestComputeNDVI:
    """Tests para :func:`compute_ndvi_from_array`."""

    def test_output_shape_matches_input(self, synthetic_band_array: NDArray) -> None:
        ndvi = compute_ndvi_from_array(synthetic_band_array)
        assert ndvi.shape == synthetic_band_array.shape[:2]

    def test_values_in_valid_range(self, synthetic_band_array: NDArray) -> None:
        ndvi = compute_ndvi_from_array(synthetic_band_array)
        valid = ndvi[~np.isnan(ndvi)]
        assert np.all(valid >= -1.0)
        assert np.all(valid <= 1.0)

    def test_cloud_pixels_become_nan(self, band_array_with_clouds: NDArray) -> None:
        """Los píxeles con CLM=1 deben producir NaN en el NDVI."""
        ndvi = compute_ndvi_from_array(band_array_with_clouds)
        cloud_block = ndvi[:10, :10]
        assert np.all(np.isnan(cloud_block))

    def test_valid_pixels_not_nan(self, band_array_with_clouds: NDArray) -> None:
        ndvi = compute_ndvi_from_array(band_array_with_clouds)
        clear_block = ndvi[10:, 10:]
        assert not np.all(np.isnan(clear_block))

    def test_known_value(self) -> None:
        """Rojo=0.1, NIR=0.4 -> NDVI = (0.4-0.1)/(0.4+0.1) = 0.6"""
        arr = np.zeros((1, 1, 5), dtype=np.float32)
        arr[0, 0, CH_RED] = 0.1
        arr[0, 0, CH_NIR] = 0.4
        ndvi = compute_ndvi_from_array(arr)
        assert pytest.approx(ndvi[0, 0], abs=1e-5) == 0.6

    def test_negative_ndvi_for_water(self) -> None:
        """Rojo > NIR -> NDVI negativo (agua / suelo desnudo)."""
        arr = np.zeros((1, 1, 5), dtype=np.float32)
        arr[0, 0, CH_RED] = 0.4
        arr[0, 0, CH_NIR] = 0.1
        assert compute_ndvi_from_array(arr)[0, 0] < 0.0

    def test_zero_denominator_becomes_nan(self) -> None:
        arr = np.zeros((3, 3, 5), dtype=np.float32)  # todas las reflectancias = 0
        ndvi = compute_ndvi_from_array(arr)
        assert np.all(np.isnan(ndvi))

    def test_wrong_shape_raises(self) -> None:
        bad = np.ones((10, 10), dtype=np.float32)
        with pytest.raises(NDVIComputationError, match="shape"):
            compute_ndvi_from_array(bad)  # type: ignore[arg-type]


class TestComputeNDWI:
    """Tests para :func:`compute_ndwi_from_array`."""

    def test_output_shape_matches_input(self, synthetic_band_array: NDArray) -> None:
        ndwi = compute_ndwi_from_array(synthetic_band_array)
        assert ndwi.shape == synthetic_band_array.shape[:2]

    def test_values_in_valid_range(self, synthetic_band_array: NDArray) -> None:
        ndwi = compute_ndwi_from_array(synthetic_band_array)
        valid = ndwi[~np.isnan(ndwi)]
        assert np.all(valid >= -1.0)
        assert np.all(valid <= 1.0)

    def test_valid_pixels_not_nan(self, band_array_with_clouds: NDArray) -> None:
        ndvi = compute_ndwi_from_array(band_array_with_clouds)
        clear_block = ndvi[10:, 10:]
        assert not np.all(np.isnan(clear_block))

    def test_known_value(self) -> None:
        """Verde=0.3, NIR=0.1 -> NDWI = (0.3-0.1)/(0.3+0.1) = 0.5"""
        arr = np.zeros((1, 1, 5), dtype=np.float32)
        arr[0, 0, CH_GREEN] = 0.3
        arr[0, 0, CH_NIR] = 0.1
        ndwi = compute_ndwi_from_array(arr)
        assert pytest.approx(ndwi[0, 0], abs=1e-5) == 0.5

    def test_vegetation_negative_ndwi(self) -> None:
        """NIR alto (vegetación) -> NDWI negativo."""
        arr = np.zeros((1, 1, 5), dtype=np.float32)
        arr[0, 0, CH_GREEN] = 0.05
        arr[0, 0, CH_NIR] = 0.50
        assert compute_ndwi_from_array(arr)[0, 0] < 0.0

    def test_cloud_pixels_become_nan(self, band_array_with_clouds: NDArray) -> None:
        ndwi = compute_ndwi_from_array(band_array_with_clouds)
        assert np.all(np.isnan(ndwi[:10, :10]))

    def test_zero_denominator_becomes_nan(self) -> None:
        arr = np.zeros((3, 3, 5), dtype=np.float32)  # todas las reflectancias = 0
        ndvi = compute_ndwi_from_array(arr)
        assert np.all(np.isnan(ndvi))

    def test_wrong_shape_raises(self) -> None:
        bad = np.ones((10, 10), dtype=np.float32)
        with pytest.raises(NDWIComputationError, match="shape"):
            compute_ndwi_from_array(bad)  # type: ignore[arg-type]


class TestIndexStats:
    """Tests para :func:`_stats` y funciones de conveniencia."""

    def test_uniform_stats(self, uniform_ndvi_array: NDArray) -> None:
        stats = _stats(uniform_ndvi_array, "NDVI")
        assert pytest.approx(stats.minimum, abs=1e-6) == 0.5
        assert pytest.approx(stats.maximum, abs=1e-6) == 0.5
        assert pytest.approx(stats.mean, abs=1e-6) == 0.5
        assert pytest.approx(stats.std, abs=1e-6) == 0.0

    def test_valid_pixel_count(self, uniform_ndvi_array: NDArray) -> None:
        stats = _stats(uniform_ndvi_array, "NDVI")
        assert stats.valid_pixel_count == uniform_ndvi_array.size

    def test_nan_excluded_from_stats(self) -> None:
        arr = np.array([0.1, 0.5, np.nan, 0.9], dtype=np.float64)
        stats = _stats(arr, "X")
        assert stats.valid_pixel_count == 3
        assert pytest.approx(stats.mean, abs=1e-5) == (0.1 + 0.5 + 0.9) / 3

    def test_all_nan_raises(self) -> None:
        arr = np.full((5, 5), np.nan, dtype=np.float64)
        with pytest.raises(NDVIComputationError, match="No hay píxeles válidos"):
            _stats(arr, "NDVI")

    def test_min_le_mean_le_max(self, synthetic_band_array: NDArray) -> None:
        stats = ndvi_stats_from_array(synthetic_band_array)
        assert stats.minimum <= stats.mean <= stats.maximum

    def test_ndwi_stats_wrapper(self, synthetic_band_array: NDArray) -> None:
        stats = ndwi_stats_from_array(synthetic_band_array)
        assert isinstance(stats, IndexStats)
        assert stats.valid_pixel_count > 0
