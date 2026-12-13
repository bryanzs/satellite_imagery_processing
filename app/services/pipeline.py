"""Orquestación: pipeline completo NDVI+NDWI+RGB y segmentación por umbral."""

from __future__ import annotations

import logging
import uuid

import numpy as np

from app.core.config import Settings
from app.core.exceptions import AreaTooLargeError, TIFFNotFoundError
from app.models.schemas import (
    Coordinate,
    IndexRequest,
    IndexResponse,
    RGBStats,
    SegmentationRequest,
    SegmentationResponse,
    SegmentationStats,
)
from app.services.indices_service import (
    compute_ndvi_from_array,
    compute_ndwi_from_array,
    ndvi_stats_from_array,
    ndwi_stats_from_array,
)
from app.services.sentinel_service import (
    CH_CLM,
    download_bands,
    save_geotiff,
    search_scenes,
)
from app.utils.cleanup import cleanup_old_outputs
from app.utils.geometry import (
    build_shapely_polygon,
    compute_area_km2,
    get_bounding_box,
    polygon_centroid,
    polygon_to_geojson_feature,
)
from app.utils.image_utils import (
    build_polygon_mask,
    save_ndvi_png,
    save_ndwi_png,
    save_rgb_png,
    save_segmentation_png,
)

logger = logging.getLogger(__name__)



async def run_ndvi_pipeline(
    request: IndexRequest,
    settings: Settings,
) -> IndexResponse:
    """Ejecuta el pipeline completo de análisis satelital.

    Pasos:
        1. Construir y validar la geometría del AOI.
        2. Buscar escenas Sentinel-2.
        3. Descargar array de 5 bandas (B02 B03 B04 B08 CLM).
        4. Calcular NDVI + NDWI desde el array en memoria (camino remoto).
        5. Guardar GeoTIFF crudo (extensión del bounding box, nodata en nubes).
        6. Rasterizar máscara de polígono.
        7. Renderizar PNGs de overlay NDVI, NDWI y RGB (recortados al polígono).
        8. Calcular estadísticas resumen del RGB (área, píxeles válidos, nubes).
        9. Ensamblar y retornar :class:`IndexResponse`.

    Args:
        request:  Solicitud API validada.
        settings: Configuración de la aplicación.

    Returns:
        :class:`IndexResponse` completamente poblado.
    """
    settings.ensure_output_dir()
    cleanup_old_outputs(settings.output_dir, settings.output_retention_hours)
    session_id = uuid.uuid4().hex[:16]
    out = settings.output_dir

    # ── 1. Geometría ─────────────────────────────────────────────────────
    shapely_poly = build_shapely_polygon(request.polygon)
    polygon_path = out / f"polygon_{session_id}.geojson"
    polygon_geojson = polygon_to_geojson_feature(shapely_poly, polygon_path)
    area_km2 = compute_area_km2(shapely_poly)
    logger.info("AOI: %.2f km²  sesión=%s", area_km2, session_id)

    if area_km2 > settings.max_area_km2:
        raise AreaTooLargeError(
            f"El área del AOI supera el máximo permitido ({settings.max_area_km2} km²)."
        )

    cloud_cover = (
        request.max_cloud_coverage
        if request.max_cloud_coverage is not None
        else settings.default_cloud_coverage
    )
    resolution = (
        request.resolution if request.resolution is not None else settings.default_resolution
    )

    # ── 2. Búsqueda de escenas ───────────────────────────────────────────
    scenes = search_scenes(
        shapely_poly=shapely_poly,
        start_date=request.start_date,
        end_date=request.end_date,
        max_cloud_coverage=cloud_cover,
        settings=settings,
    )
    best_scene = scenes[0]

    # ── 3. Descarga del array de 5 bandas ────────────────────────────────
    band_array = download_bands(
        shapely_poly=shapely_poly,
        scene=best_scene,
        resolution=resolution,
        settings=settings,
    )

    # ── 4. Cómputo remoto de índices ─────────────────────────────────────
    ndvi_array = compute_ndvi_from_array(band_array)
    ndwi_array = compute_ndwi_from_array(band_array)
    ndvi_stats = ndvi_stats_from_array(band_array)
    ndwi_stats = ndwi_stats_from_array(band_array)

    # ── 5. Guardar GeoTIFF crudo ─────────────────────────────────────────
    raw_tiff_path = out / f"raw_{session_id}.tif"
    save_geotiff(band_array, shapely_poly, raw_tiff_path)

    # ── 6. Máscara de píxeles del polígono ───────────────────────────────
    rows, cols = ndvi_array.shape
    bbox = get_bounding_box(shapely_poly)
    poly_mask = build_polygon_mask(shapely_poly, rows, cols, bbox)

    # ── 7. Renderizar PNGs de overlay ───────────────────────────────────
    save_ndvi_png(ndvi_array, out / f"ndvi_{session_id}.png", polygon_mask=poly_mask)
    save_ndwi_png(ndwi_array, out / f"ndwi_{session_id}.png", polygon_mask=poly_mask)
    save_rgb_png(band_array,  out / f"rgb_{session_id}.png",  polygon_mask=poly_mask)

    # ── 8. Estadísticas resumen del RGB ─────────────────────────────────
    clm = band_array[:, :, CH_CLM] >= 0.5   # píxeles nube (bbox completo)
    inside = poly_mask                      # píxeles dentro del polígono
    cloud_inside = clm & inside
    valid_inside  = inside & ~clm

    rgb_stats = RGBStats(
        aoi_area_km2=round(area_km2, 4),
        valid_pixel_count=int(np.sum(valid_inside)),
        cloud_pixel_count=int(np.sum(cloud_inside)),
        cloud_pct=round(float(np.sum(cloud_inside)) / max(int(np.sum(inside)), 1) * 100, 2),
    )

    # ── 9. Ensamblar respuesta ───────────────────────────────────────────
    lng, lat = polygon_centroid(shapely_poly)

    return IndexResponse(
        session_id=session_id,
        scene=best_scene,
        ndvi_stats=ndvi_stats,
        ndwi_stats=ndwi_stats,
        rgb_stats=rgb_stats,
        ndvi_image_url=f"/outputs/ndvi_{session_id}.png",
        ndwi_image_url=f"/outputs/ndwi_{session_id}.png",
        rgb_image_url=f"/outputs/rgb_{session_id}.png",
        map_center=Coordinate(lng=lng, lat=lat),
        polygon_geojson=polygon_geojson,
    )


async def run_segmentation_pipeline(
    request: SegmentationRequest,
    settings: Settings,
) -> SegmentationResponse:
    """Segmenta píxeles de agua y bosque umbralizando los arrays NDVI y NDWI.

    Carga el GeoTIFF crudo de la sesión desde el directorio de salidas,
    aplica los umbrales provistos por el usuario y renderiza un PNG de overlay.

    Agua   : NDWI >  ``ndwi_threshold``  (azul)
    Bosque : NDVI >  ``ndvi_threshold``  (verde), excluyendo píxeles de agua

    Args:
        request:  Solicitud de segmentación validada.
        settings: Configuración de la aplicación.

    Returns:
        :class:`SegmentationResponse` con conteos de píxeles, áreas y URL de imagen.

    Raises:
        TIFFNotFoundError: Cuando el GeoTIFF crudo de la sesión no existe.
    """
    out = settings.output_dir
    raw_tiff = out / f"raw_{request.session_id}.tif"
    if not raw_tiff.exists():
        raise TIFFNotFoundError(
            f"No se encontró GeoTIFF crudo para la sesión '{request.session_id}'. "
            "Ejecuta primero el análisis NDVI."
        )

    # Re-abrir TIFF crudo para recuperar el array de bandas
    import rasterio
    with rasterio.open(raw_tiff) as src:
        b02 = src.read(1).astype(np.float32)
        b03 = src.read(2).astype(np.float32)
        b04 = src.read(3).astype(np.float32)
        b08 = src.read(4).astype(np.float32)
        rows, cols = src.height, src.width
        transform = src.transform
        nodata = src.nodata if src.nodata is not None else -9999.0

    # Crear una máscara basada en el GeoJSON guardado
    import json
    polygon_path = out / f"polygon_{request.session_id}.geojson"
    with open(polygon_path) as f:
        geojson_data = json.load(f)
    # invert=True hace que los píxeles DENTRO del polígono sean True
    polygon_mask = rasterio.features.geometry_mask(
        [geojson_data],
        out_shape=(rows, cols),
        transform=transform,
        invert=True
    )

    # Reconstruir array de 5 bandas liviano (CLM derivado del nodata)
    clm = (b02 <= nodata + 1.0).astype(np.float32)
    band_array = np.stack([b02, b03, b04, b08, clm], axis=-1)

    ndvi_arr = compute_ndvi_from_array(band_array)
    ndwi_arr = compute_ndwi_from_array(band_array)

    # Máscara de píxeles válidos: dentro del polígono y sin nube/nodata
    valid_mask = polygon_mask & ~(clm.astype(bool))

    water_mask  = (ndwi_arr > request.ndwi_threshold) & valid_mask
    forest_mask = (ndvi_arr > request.ndvi_threshold) & valid_mask

    # Convertir píxel -> km² usando el tamaño de píxel real del transform afín
    # con corrección de latitud media mediante pyproj.Geod
    px_w = abs(float(transform.a))   # grados por píxel (longitud)
    px_h = abs(float(transform.e))   # grados por píxel (latitud)
    # Mid-latitude correction using centre latitude
    import pyproj
    centre_lat = float(transform.f) + px_h * rows / 2
    geod = pyproj.Geod(ellps="WGS84")
    _, _, dist_e = geod.inv(0, centre_lat, px_w, centre_lat)
    _, _, dist_n = geod.inv(0, centre_lat, 0, centre_lat + px_h)
    px_area_km2 = (dist_e * dist_n) / 1e6

    n_valid   = max(int(np.sum(valid_mask)), 1)
    n_water   = int(np.sum(water_mask))
    n_forest  = int(np.sum(forest_mask))

    file_name = f"seg_{request.session_id}_w{n_water}_f{n_forest}.png"
    seg_img_path = out / file_name
    save_segmentation_png(water_mask, forest_mask, seg_img_path)#, polygon_mask=polygon_mask)

    return SegmentationResponse(
        session_id=request.session_id,
        stats=SegmentationStats(
            water_pixel_count=n_water,
            water_area_km2=round(n_water * px_area_km2, 4),
            water_pct=round(n_water / n_valid * 100, 2),
            forest_pixel_count=n_forest,
            forest_area_km2=round(n_forest * px_area_km2, 4),
            forest_pct=round(n_forest / n_valid * 100, 2),
            ndwi_threshold=request.ndwi_threshold,
            ndvi_threshold=request.ndvi_threshold,
        ),
        segmentation_image_url=f"/outputs/{file_name}",
    )
