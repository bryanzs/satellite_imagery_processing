"""Cálculo de NDVI y NDWI."""

from __future__ import annotations

import logging

import numpy as np
from numpy.typing import NDArray

from app.core.exceptions import NDVIComputationError, NDWIComputationError
from app.models.schemas import IndexStats
from app.services.sentinel_service import CH_CLM, CH_GREEN, CH_NIR, CH_RED

logger = logging.getLogger(__name__)



def _safe_ratio(
    a: NDArray[np.floating],
    b: NDArray[np.floating],
    mask: NDArray[np.bool_],
) -> NDArray[np.floating]:
    """Calcula ``(a - b) / (a + b)`` con NaN donde el denominador es 0 o enmascarado.

    Args:
        a:    Sumando del numerador ``(filas, cols)``.
        b:    Sumando del denominador ``(filas, cols)``.
        mask: True donde los píxeles deben ser NaN.

    Returns:
        Array float64 de cocientes; NaN para píxeles inválidos.
    """
    a = np.where(mask, 0.0, a.astype(np.float64))
    b = np.where(mask, 0.0, b.astype(np.float64))
    denom = a + b
    with np.errstate(invalid="ignore", divide="ignore"):
        result: NDArray[np.floating] = np.where(
            (denom == 0.0) | mask,
            np.nan,
            (a - b) / denom,
        )
    return result


def _stats(index_array: NDArray[np.floating], name: str) -> IndexStats:
    """Calcula estadísticas descriptivas ignorando píxeles NaN.

    Args:
        index_array: Array float 2-D (puede contener NaN).
        name:        Nombre del índice para logging (ej. ``"NDVI"``).

    Returns:
        :class:`IndexStats` poblado.

    Raises:
        NDVIComputationError: Cuando no quedan píxeles válidos.
    """
    valid = index_array[~np.isnan(index_array)]
    if valid.size == 0:
        raise NDVIComputationError(
            f"No hay píxeles válidos para {name}. "
            "Intenta relajar el umbral de nubes o ampliar el rango de fechas."
        )
    stats = IndexStats(
        minimum=float(np.min(valid)),
        maximum=float(np.max(valid)),
        mean=float(np.mean(valid)),
        std=float(np.std(valid)),
        valid_pixel_count=int(valid.size),
    )
    logger.info(
        "%s – min=%.3f max=%.3f media=%.3f  (%d px válidos)",
        name, stats.minimum, stats.maximum, stats.mean, stats.valid_pixel_count,
    )
    return stats


def _cloud_mask_from_array(band_array: NDArray[np.floating]) -> NDArray[np.bool_]:
    """Construye una máscara de nube desde el canal CLM (canal 4).

    CLM ≥ 0.5 indica nube.

    Args:
        band_array: Shape ``(filas, cols, 5)`` — el último canal es CLM.

    Returns:
        Máscara booleana ``(filas, cols)`` — True = nube / sin datos.
    """
    clm: NDArray[np.floating] = band_array[:, :, CH_CLM]
    return clm >= 0.5


def compute_ndvi_from_array(band_array: NDArray[np.floating]) -> NDArray[np.floating]:
    """Calcula NDVI = (NIR − Rojo) / (NIR + Rojo) desde un array de 5 bandas.

    Args:
        band_array: Shape ``(filas, cols, 5)`` — B02 B03 B04 B08 CLM.

    Returns:
        Array float64 2-D NDVI; NaN donde nube/inválido.

    Raises:
        NDVIComputationError: Si la forma del array es inesperada.
    """
    if band_array.ndim != 3 or band_array.shape[2] < 4:
        raise NDVIComputationError(
            f"Se esperaba shape (filas, cols, ≥4), se recibió {band_array.shape}."
        )
    red = band_array[:, :, CH_RED].astype(np.float64)
    nir = band_array[:, :, CH_NIR].astype(np.float64)
    mask = _cloud_mask_from_array(band_array)
    return _safe_ratio(nir, red, mask)


def compute_ndwi_from_array(band_array: NDArray[np.floating]) -> NDArray[np.floating]:
    """Calcula NDWI = (Verde − NIR) / (Verde + NIR) desde un array de 5 bandas.

    Args:
        band_array: Shape ``(filas, cols, 5)`` — B02 B03 B04 B08 CLM.

    Returns:
        Array float64 2-D NDWI; NaN donde nube/inválido.

    Raises:
        NDWIComputationError: Si la forma del array es inesperada.
    """
    if band_array.ndim != 3 or band_array.shape[2] < 4:
        raise NDWIComputationError(
            f"Se esperaba shape (filas, cols, ≥4), se recibió {band_array.shape}."
        )
    green = band_array[:, :, CH_GREEN].astype(np.float64)
    nir = band_array[:, :, CH_NIR].astype(np.float64)
    mask = _cloud_mask_from_array(band_array)
    return _safe_ratio(green, nir, mask)


def ndvi_stats_from_array(band_array: NDArray[np.floating]) -> IndexStats:
    """Atajo: array de 5 bandas -> :class:`IndexStats` de NDVI.

    Args:
        band_array: Array de 5 bandas ``(filas, cols, 5)``.

    Returns:
        :class:`IndexStats` para NDVI.
    """
    return _stats(compute_ndvi_from_array(band_array), "NDVI")


def ndwi_stats_from_array(band_array: NDArray[np.floating]) -> IndexStats:
    """Atajo: array de 5 bandas -> :class:`IndexStats` de NDWI.

    Args:
        band_array: Array de 5 bandas ``(filas, cols, 5)``.

    Returns:
        :class:`IndexStats` para NDWI.
    """
    return _stats(compute_ndwi_from_array(band_array), "NDWI")
