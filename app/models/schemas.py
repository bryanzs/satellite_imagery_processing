"""Modelos Pydantic para validación de solicitudes y serialización de respuestas."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field, field_validator, model_validator


class Coordinate(BaseModel):
    """Par de coordenadas geográficas (longitud, latitud)."""

    lng: float = Field(..., ge=-180.0, le=180.0, description="Longitud en grados decimales")
    lat: float = Field(..., ge=-90.0, le=90.0, description="Latitud en grados decimales")


class Polygon(BaseModel):
    """Polígono cerrado expresado como lista ordenada de coordenadas."""

    coordinates: list[Coordinate] = Field(
        ..., min_length=3, description="Mínimo 3 vértices (el anillo se cierra automáticamente)"
    )

    @field_validator("coordinates")
    @classmethod
    def at_least_three_unique_points(cls, v: list[Coordinate]) -> list[Coordinate]:
        """Valida que el polígono tenga al menos 3 puntos únicos."""
        if len(v) < 3:
            raise ValueError("Un polígono requiere al menos 3 pares de coordenadas.")
        unique = {(c.lng, c.lat) for c in v}
        if len(unique) < 3:
            raise ValueError("Todos los vértices no pueden ser idénticos.")
        return v

    def to_wgs84_list(self) -> list[tuple[float, float]]:
        """Retorna las coordenadas como [(lng, lat), ...] con el anillo cerrado."""
        coords = [(c.lng, c.lat) for c in self.coordinates]
        if coords[0] != coords[-1]:
            coords.append(coords[0])
        return coords


class IndexRequest(BaseModel):
    """Cuerpo de la solicitud para el endpoint de análisis NDVI."""

    polygon: Polygon = Field(..., description="Polígono del Área de Interés (AOI)")
    start_date: str = Field(
        ...,
        pattern=r"^\d{4}-\d{2}-\d{2}$",
        description="Fecha de inicio de búsqueda (YYYY-MM-DD)",
    )
    end_date: str = Field(
        ...,
        pattern=r"^\d{4}-\d{2}-\d{2}$",
        description="Fecha de fin de búsqueda (YYYY-MM-DD)",
    )
    max_cloud_coverage: float | None = Field(
        default=None,
        ge=0.0,
        le=100.0,
        description="Cobertura máxima de nubes permitida en porcentaje (0–100).",
    )
    resolution: int | None = Field(
        default=None,
        ge=10,
        le=60,
        description="Resolución espacial en metros. Valores soportados: 10, 20, 60.",
    )

    @model_validator(mode="after")
    def end_after_start(self) -> IndexRequest:
        """Valida que la fecha de fin sea igual o posterior a la de inicio."""
        if self.end_date < self.start_date:
            raise ValueError("end_date must be equal to or later than start_date.")
        return self


class SegmentationRequest(BaseModel):
    """Cuerpo de la solicitud para el endpoint de segmentación por umbral."""

    session_id: str = Field(..., description="ID de sesión retornado por el endpoint de análisis NDVI")
    ndwi_threshold: float = Field(
        default=0.0,
        ge=-1.0,
        le=1.0,
        description="Píxeles con NDWI > umbral se clasifican como agua.",
    )
    ndvi_threshold: float = Field(
        default=0.3,
        ge=-1.0,
        le=1.0,
        description="Píxeles con NDVI > umbral se clasifican como área forestal/vegetación.",
    )


class IndexStats(BaseModel):
    """Estadísticas descriptivas para un raster de índice espectral (NDVI o NDWI)."""

    minimum: float
    maximum: float
    mean: float
    std: float
    valid_pixel_count: int


class SceneInfo(BaseModel):
    """Metadatos sobre la escena Sentinel-2 seleccionada."""

    scene_id: str
    acquisition_date: str
    cloud_coverage: float
    tile_id: str | None = None


class RGBStats(BaseModel):
    """Estadísticas resumen para la capa RGB del AOI."""

    aoi_area_km2: float = Field(..., description="Área del AOI en km²")
    valid_pixel_count: int = Field(..., description="Píxeles con datos válidos (sin nube)")
    cloud_pixel_count: int = Field(..., description="Píxeles enmascarados como nube")
    cloud_pct: float = Field(..., description="Porcentaje de píxeles nube dentro del AOI")


class IndexResponse(BaseModel):
    """Respuesta completa retornada por el endpoint de análisis NDVI."""

    session_id: str = Field(..., description="ID único de sesión para llamadas de segmentación posteriores")
    scene: SceneInfo
    ndvi_stats: IndexStats
    ndwi_stats: IndexStats
    rgb_stats: RGBStats
    ndvi_image_url: str = Field(..., description="URL del PNG de overlay NDVI (recortado al polígono)")
    ndwi_image_url: str = Field(..., description="URL del PNG de overlay NDWI (recortado al polígono)")
    rgb_image_url: str = Field(..., description="URL del PNG de color natural RGB")
    map_center: Coordinate
    polygon_geojson: dict[str, Any]


class SegmentationStats(BaseModel):
    """Estadísticas de resultado para una segmentación por umbral."""

    water_pixel_count: int
    water_area_km2: float
    water_pct: float = Field(..., description="Agua como % de los píxeles válidos del AOI")
    forest_pixel_count: int
    forest_area_km2: float
    forest_pct: float = Field(..., description="Bosque/vegetación como % de los píxeles válidos del AOI")
    ndwi_threshold: float
    ndvi_threshold: float


class SegmentationResponse(BaseModel):
    """Respuesta del endpoint de segmentación."""

    session_id: str
    stats: SegmentationStats
    segmentation_image_url: str = Field(..., description="URL del PNG de overlay de segmentación")
