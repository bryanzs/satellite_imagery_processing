"""Utilidades geométricas: validación, cálculo de área y helpers GeoJSON."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pyproj
from shapely import to_geojson as ShapelyToGeoJSON  # noqa: N812
from shapely.geometry import Polygon as ShapelyPolygon
from shapely.ops import transform

from app.models.schemas import Polygon


def build_shapely_polygon(polygon: Polygon) -> ShapelyPolygon:
    """Convierte un modelo :class:`Polygon` en un polígono Shapely.

    Args:
        polygon: Polígono validado proveniente de la solicitud API.

    Returns:
        Objeto ``Polygon`` de Shapely.
    """
    coords = polygon.to_wgs84_list()
    shapely_poly = ShapelyPolygon(coords)

    if not shapely_poly.is_valid:
        from shapely.validation import make_valid
        shapely_poly = make_valid(shapely_poly)

    return shapely_poly


def compute_area_km2(shapely_poly: ShapelyPolygon) -> float:
    """Calcula el área geodésica de un polígono en kilómetros cuadrados.

    Usa una proyección de igual área (``EPSG:6933``) para mayor precisión.

    Args:
        shapely_poly: Polígono Shapely en WGS-84 (EPSG:4326).

    Returns:
        Área en km².
    """
    wgs84 = pyproj.CRS("EPSG:4326")
    equal_area = pyproj.CRS("EPSG:6933")

    project = pyproj.Transformer.from_crs(wgs84, equal_area, always_xy=True).transform
    projected = transform(project, shapely_poly)
    area_m2: float = projected.area / 1_000_000.0
    return area_m2


def polygon_to_geojson_feature(shapely_poly: ShapelyPolygon, output_path: Path) -> dict[str, Any]:
    """Serializa un polígono Shapely como diccionario GeoJSON Feature.

    Args:
        shapely_poly: Polígono a serializar.

    Returns:
        Diccionario GeoJSON Feature.
    """
    geojson_str = ShapelyToGeoJSON(shapely_poly)

    with open(output_path, "w") as f:
        f.write(geojson_str)

    return {
        "type": "Feature",
        "geometry": json.loads(geojson_str),
        "properties": {},
    }


def get_bounding_box(
    shapely_poly: ShapelyPolygon,
) -> tuple[float, float, float, float]:
    """Retorna el bounding box (min_lng, min_lat, max_lng, max_lat).

    Args:
        shapely_poly: Polígono de entrada.

    Returns:
        Tupla ``(min_x, min_y, max_x, max_y)`` en grados WGS-84.
    """
    return shapely_poly.bounds


def polygon_centroid(shapely_poly: ShapelyPolygon) -> tuple[float, float]:
    """Retorna el centroide ``(lng, lat)`` del polígono.

    Args:
        shapely_poly: Polígono de entrada.

    Returns:
        ``(longitud, latitud)`` del centroide.
    """
    centroid = shapely_poly.centroid
    return centroid.x, centroid.y
