"""Integración con Sentinel Hub: búsqueda, descarga y exportación GeoTIFF de 5 bandas."""

from __future__ import annotations

import logging
from datetime import datetime
from pathlib import Path

import numpy as np
import rasterio
from numpy.typing import NDArray
from rasterio.crs import CRS as RasterioCRS  # noqa: N811
from rasterio.transform import from_bounds
from sentinelhub import (
    CRS,
    BBox,
    DataCollection,
    MimeType,
    SentinelHubCatalog,
    SentinelHubRequest,
    SHConfig,
    bbox_to_dimensions,
)
from sentinelhub import DownloadFailedException as SentinelHubException
from shapely.geometry import Polygon as ShapelyPolygon

from app.core.config import Settings
from app.core.exceptions import (
    CredentialsNotConfiguredError,
    ImageDownloadError,
    NoImagesFoundError,
)
from app.models.schemas import SceneInfo
from app.utils.geometry import get_bounding_box

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Orden de bandas (índice de canal en el array retornado y en el GeoTIFF guardado)
# ---------------------------------------------------------------------------
BAND_NAMES: list[str] = ["B02", "B03", "B04", "B08", "CLM"]
# Índices de canal (base 0)
CH_BLUE = 0   # B02 – usado para RGB
CH_GREEN = 1  # B03 – usado para NDWI (Verde−NIR)/(Verde+NIR)
CH_RED = 2    # B04 – usado para NDVI (NIR−Rojo)/(NIR+Rojo) y RGB
CH_NIR = 3    # B08 – usado tanto para NDVI como NDWI
CH_CLM = 4    # Máscara de nube (0=despejado, 1=nube)

# ---------------------------------------------------------------------------
# Evalscript — 5 bandas: B02 B03 B04 B08 CLM (todas en reflectancia float32)
# CLM se retorna como 0.0 / 1.0 para enmascarar en Python en lugar de quemar
# -9999 en cada banda — mantiene el TIFF con datos de reflectancia limpios.
# ---------------------------------------------------------------------------
_EVALSCRIPT_5BAND = """
//VERSION=3
function setup() {
    return {
        input: [{
            bands: ["B02", "B03", "B04", "B08", "CLM"],
            units: ["REFLECTANCE", "REFLECTANCE", "REFLECTANCE", "REFLECTANCE", "DN"]
        }],
        output: {
            bands: 5,
            sampleType: "FLOAT32"
        }
    };
}

function evaluatePixel(sample) {
    return [
        sample.B02,
        sample.B03,
        sample.B04,
        sample.B08,
        sample.CLM   // 0.0 = despejado, 1.0 = nube
    ];
}
"""


def _build_sh_config(settings: Settings) -> SHConfig:
    """Construye un :class:`SHConfig` desde la configuración de la aplicación.

    Raises:
        CredentialsNotConfiguredError: Cuando las credenciales no están configuradas.
    """
    if not settings.client_id or not settings.client_secret:
        raise CredentialsNotConfiguredError(
            "Las credenciales de Sentinel Hub no están configuradas. "
            "Define CLIENT_ID y CLIENT_SECRET en tu archivo .env."
        )
    config = SHConfig()
    config.sh_client_id = settings.client_id
    config.sh_client_secret = settings.client_secret

    # CDSE — agrega estos dos parámetros
    config.sh_base_url = "https://sh.dataspace.copernicus.eu"
    config.sh_token_url = "https://identity.dataspace.copernicus.eu/auth/realms/CDSE/protocol/openid-connect/token"
    return config


def search_scenes(
    shapely_poly: ShapelyPolygon,
    start_date: str,
    end_date: str,
    max_cloud_coverage: float,
    settings: Settings,
) -> list[SceneInfo]:
    """Busca escenas Sentinel-2 L2A que intersecten el AOI.

    Args:
        shapely_poly:       Polígono AOI en WGS-84.
        start_date:         Fecha de inicio de búsqueda ``YYYY-MM-DD`` (inclusive).
        end_date:           Fecha de fin de búsqueda ``YYYY-MM-DD`` (inclusive).
        max_cloud_coverage: Porcentaje máximo de cobertura de nubes (0–100).
        settings:           Configuración de la aplicación.

    Returns:
        Lista de :class:`SceneInfo` ordenada por cobertura de nubes (ascendente).

    Raises:
        CredentialsNotConfiguredError: Cuando faltan las credenciales.
        NoImagesFoundError:            Cuando no se encuentran escenas que cumplan los criterios.
    """
    config = _build_sh_config(settings)
    catalog = SentinelHubCatalog(config=config)

    bbox_bounds = get_bounding_box(shapely_poly)
    bbox = BBox(bbox=bbox_bounds, crs=CRS.WGS84)

    search_iter = catalog.search(
        DataCollection.SENTINEL2_L2A.define_from(
            "SENTINEL2_L2A_CDSE",
            service_url="https://sh.dataspace.copernicus.eu"
        ),
        bbox=bbox,
        time=(start_date, end_date),
        filter=f"eo:cloud_cover <= {max_cloud_coverage}",
        fields={
            "include": [
                "id",
                "properties.datetime",
                "properties.eo:cloud_cover",
                "properties.s2:granule_id",
            ],
            "exclude": [],
        },
    )

    scenes: list[SceneInfo] = []
    for result in search_iter:
        props = result.get("properties", {})
        acq_dt = props.get("datetime", "")
        try:
            acq_date = datetime.fromisoformat(acq_dt.replace("Z", "+00:00")).date().isoformat()
        except (ValueError, AttributeError):
            acq_date = acq_dt[:10] if acq_dt else "unknown"

        scenes.append(
            SceneInfo(
                scene_id=result.get("id", "unknown"),
                acquisition_date=acq_date,
                cloud_coverage=float(props.get("eo:cloud_cover", 0.0)),
                tile_id=props.get("s2:granule_id"),
            )
        )

    scenes.sort(key=lambda s: s.cloud_coverage)

    if not scenes:
        raise NoImagesFoundError(
            f"No se encontraron escenas Sentinel-2 para el AOI y rango de fechas "
            f"indicados ({start_date} -> {end_date}) con ≤{max_cloud_coverage}% de cobertura de nubes."
        )

    logger.info(
        "Se encontraron %d escena(s). La mejor: %s (%.1f%% nubes)",
        len(scenes), scenes[0].scene_id, scenes[0].cloud_coverage,
    )
    return scenes


def download_bands(
    shapely_poly: ShapelyPolygon,
    scene: SceneInfo,
    resolution: int,
    settings: Settings,
) -> NDArray[np.floating]:
    """Descarga 5 bandas (B02 B03 B04 B08 CLM) para una escena específica.

    Args:
        shapely_poly: Polígono AOI en WGS-84.
        scene:        Metadatos de la escena de :func:`search_scenes`.
        resolution:   Resolución espacial en metros (10, 20 o 60).
        settings:     Configuración de la aplicación.

    Returns:
        Array float32 de shape ``(filas, cols, 5)``.
        El orden de canales sigue :data:`BAND_NAMES`.
        El canal CLM es 0.0 (despejado) o 1.0 (nube).

    Raises:
        CredentialsNotConfiguredError: Cuando faltan las credenciales.
        ImageDownloadError:            En caso de fallo en la descarga.
    """
    config = _build_sh_config(settings)

    bbox_bounds = get_bounding_box(shapely_poly)
    bbox = BBox(bbox=bbox_bounds, crs=CRS.WGS84)
    size = bbox_to_dimensions(bbox, resolution=resolution)

    logger.info(
        "Descargando array de 5 bandas para escena %s (%dx%d px @ %dm)",
        scene.scene_id, size[0], size[1], resolution,
    )

    try:
        request = SentinelHubRequest(
            evalscript=_EVALSCRIPT_5BAND,
            input_data=[
                SentinelHubRequest.input_data(
                    data_collection=DataCollection.SENTINEL2_L2A.define_from(
                        "SENTINEL2_L2A_CDSE",
                        service_url="https://sh.dataspace.copernicus.eu"
                    ),
                    time_interval=(scene.acquisition_date, scene.acquisition_date),
                    other_args={"dataFilter": {"mosaickingOrder": "leastCC"}},
                )
            ],
            responses=[SentinelHubRequest.output_response("default", MimeType.TIFF)],
            bbox=bbox,
            size=size,
            config=config,
        )
        data = request.get_data()
    except SentinelHubException as exc:
        raise ImageDownloadError(f"La solicitud a Sentinel Hub falló: {exc}") from exc

    if not data:
        raise ImageDownloadError("Se recibió una respuesta vacía de Sentinel Hub.")

    arr = np.array(data[0], dtype=np.float32)
    logger.info("Array descargado — shape: %s", arr.shape)
    return arr


def save_geotiff(
    band_array: NDArray[np.floating],
    shapely_poly: ShapelyPolygon,
    output_path: Path,
    *,
    nodata: float = -9999.0,
) -> Path:
    """Guarda el array de 5 bandas (sin CLM) como GeoTIFF georreferenciado.

    Las bandas escritas son: B02, B03, B04, B08 (4 bandas). CLM se descarta
    porque es una máscara de bits, no un valor de reflectancia, y confundiría
    a las herramientas de análisis. Los píxeles nublados (CLM==1) reciben *nodata*.

    El archivo usa EPSG:4326 (WGS-84) con una transformación afín derivada del
    bounding box del polígono.

    Args:
        band_array:   Array float32 ``(filas, cols, 5)`` de :func:`download_bands`.
        shapely_poly: Polígono AOI en WGS-84 — usado para construir la transformación.
        output_path:  Ruta de destino ``.tif`` (directorios padre creados si no existen).
        nodata:       Valor escrito en píxeles enmascarados por nube.

    Returns:
        Ruta absoluta del GeoTIFF guardado.
    """
    output_path.parent.mkdir(parents=True, exist_ok=True)

    rows, cols, _ = band_array.shape
    min_x, min_y, max_x, max_y = get_bounding_box(shapely_poly)
    transform = from_bounds(min_x, min_y, max_x, max_y, cols, rows)

    # Máscara de nube: canal CLM == 1.0 -> nodata
    cloud_mask = band_array[:, :, CH_CLM] >= 0.5  # (filas, cols) bool

    # Escribir solo las 4 bandas de reflectancia
    reflectance_bands = [CH_BLUE, CH_GREEN, CH_RED, CH_NIR]
    written_names = [BAND_NAMES[i] for i in reflectance_bands]

    with rasterio.open(
        output_path,
        "w",
        driver="GTiff",
        height=rows,
        width=cols,
        count=len(reflectance_bands),
        dtype=np.float32,
        crs=RasterioCRS.from_epsg(4326),
        transform=transform,
        nodata=nodata,
        compress="deflate",
    ) as dst:
        for out_idx, ch_idx in enumerate(reflectance_bands, start=1):
            band = band_array[:, :, ch_idx].copy()
            band[cloud_mask] = nodata
            dst.write(band, out_idx)
        dst.update_tags(bands=",".join(written_names))

    logger.info("GeoTIFF guardado -> %s (%dx%d, %d bandas)", output_path, rows, cols, len(reflectance_bands))
    return output_path.resolve()
