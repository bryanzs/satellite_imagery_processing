"""Router de la API: análisis NDVI, segmentación por umbral y descarga de archivos."""

from __future__ import annotations

import logging
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException

from app.core.config import Settings, get_settings
from app.core.exceptions import (
    AreaTooLargeError,
    CredentialsNotConfiguredError,
    InvalidGeometryError,
    MaskError,
    NDVIComputationError,
    NDWIComputationError,
    NoImagesFoundError,
    TIFFNotFoundError,
)
from app.models.schemas import (
    IndexRequest,
    IndexResponse,
    SegmentationRequest,
    SegmentationResponse,
)
from app.services.pipeline import run_ndvi_pipeline, run_segmentation_pipeline

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1", tags=["sentinel-ndvi"])
SettingsDep = Annotated[Settings, Depends(get_settings)]


def _handle_pipeline_error(exc: Exception) -> None:
    """Mapea excepciones de dominio a respuestas HTTP.

    Args:
        exc: La excepción capturada.

    Raises:
        HTTPException: Siempre.
    """
    mapping: list[tuple[type, int, str]] = [
        (CredentialsNotConfiguredError, 503, "Sentinel Hub not configured"),
        (InvalidGeometryError,          422, "Invalid geometry"),
        (AreaTooLargeError,             422, "Area too large"),
        (NoImagesFoundError,            404, "No images found"),
        (TIFFNotFoundError,             404, "Session not found"),
        (MaskError,                     500, "Polygon masking failed"),
        (NDVIComputationError,          500, "NDVI computation error"),
        (NDWIComputationError,          500, "NDWI computation error"),
    ]
    for exc_type, code, prefix in mapping:
        if isinstance(exc, exc_type):
            raise HTTPException(status_code=code, detail=f"{prefix}: {exc}") from exc
    logger.exception("Error inesperado en el pipeline")
    raise HTTPException(status_code=500, detail="Ocurrió un error interno del servidor.") from exc


@router.post(
    "/ndvi",
    response_model=IndexResponse,
    summary="Análisis completo: NDVI + NDWI + RGB + GeoTIFF",
    description=(
        "Descarga la mejor escena Sentinel-2 disponible para el polígono y rango de fechas "
        "indicados. Calcula NDVI y NDWI (por camino remoto y local desde el GeoTIFF), "
        "recorta los resultados al polígono y retorna URLs de overlay PNG y enlaces de descarga TIFF."
    ),
)
async def analyse_ndvi(request: IndexRequest, settings: SettingsDep) -> IndexResponse:
    """Ejecuta el pipeline completo de análisis satelital.

    Args:
        request:  Cuerpo de solicitud validado.
        settings: Configuración de la aplicación inyectada.

    Returns:
        :class:`IndexResponse` con estadísticas, URLs de overlay y enlaces TIFF.
    """
    try:
        return await run_ndvi_pipeline(request, settings)
    except Exception as exc:
        _handle_pipeline_error(exc)


@router.post(
    "/segment",
    response_model=SegmentationResponse,
    summary="Segmentación de agua y área forestal por umbral",
    description=(
        "Segmenta agua (NDWI > umbral_ndwi) y vegetación forestal "
        "(NDVI > umbral_ndvi) desde el array de bandas de una sesión previa."
    ),
)
async def segment(request: SegmentationRequest, settings: SettingsDep) -> SegmentationResponse:
    """Ejecuta la segmentación por umbral sobre el GeoTIFF de una sesión previa.

    Args:
        request:  Solicitud de segmentación validada.
        settings: Configuración de la aplicación inyectada.

    Returns:
        :class:`SegmentationResponse` con conteos, áreas y URL del overlay.
    """
    try:
        return await run_segmentation_pipeline(request, settings)
    except Exception as exc:
        _handle_pipeline_error(exc)


@router.get(
        "/health",
        summary="Verificación de salud del servicio",
        response_model=dict
)
async def health_check(settings: SettingsDep) -> dict:
    """Retorna el estado del servicio y un resumen de configuración.

    Args:
        settings: Configuración de la aplicación inyectada.

    Returns:
        Diccionario con el estado y parámetros de configuración activos.
    """
    return {
        "status": "ok",
        "version": settings.api_version,
        "sentinel_hub_configured": bool(
            settings.sentinelhub_client_id and settings.sentinelhub_client_secret
        ),
        "default_cloud_coverage": settings.default_cloud_coverage,
        "default_resolution_m": settings.default_resolution,
        "max_area_km2": settings.max_area_km2,
    }
