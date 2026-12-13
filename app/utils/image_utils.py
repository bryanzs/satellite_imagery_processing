from __future__ import annotations

from pathlib import Path

import matplotlib
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.colors import Normalize
from numpy.typing import NDArray

matplotlib.use("Agg")

# Compresión máxima de Pillow: reduce el peso de los overlays sin pérdida visual.
_PNG_SAVE_KWARGS: dict[str, int | bool] = {"optimize": True, "compress_level": 9}


def build_polygon_mask(
    shapely_poly: object,
    rows: int,
    cols: int,
    bbox: tuple[float, float, float, float],
) -> NDArray[np.bool_]:
    """Rasteriza un polígono Shapely en una máscara booleana de píxeles.

    Los píxeles cuyo centro cae **dentro** del polígono son ``True``.

    Args:
        shapely_poly: Polígono Shapely en WGS-84.
        rows:         Alto del raster en píxeles.
        cols:         Ancho del raster en píxeles.
        bbox:         ``(min_lng, min_lat, max_lng, max_lat)`` correspondiente al raster.

    Returns:
        Array booleano ``(rows, cols)`` — True dentro del polígono.
    """
    from rasterio.features import geometry_mask
    from rasterio.transform import from_bounds
    from shapely.geometry import mapping

    transform = from_bounds(*bbox, width=cols, height=rows)
    # geometry_mask retorna True donde la geometría NO está presente (invertido)
    mask = geometry_mask(
        [mapping(shapely_poly)],
        out_shape=(rows, cols),
        transform=transform,
        invert=True,    # True = DENTRO del polígono
        all_touched=True,
    )
    return mask


def _render_index_png(
    index_array: NDArray[np.floating],
    output_path: Path,
    polygon_mask: NDArray[np.bool_] | None,
    cmap: str,
    vmin: float,
    vmax: float,
    dpi: int,
) -> Path:
    """Renderiza cualquier array 2-D de índice como PNG transparente para overlay.

    Args:
        index_array:  Array float 2-D (NaN = sin datos).
        output_path:  Ruta del archivo de destino.
        polygon_mask: Máscara booleana opcional — True = dentro del polígono.
                      Los píxeles exteriores reciben alpha=0.
                      Si es ``None``, solo los píxeles NaN son transparentes.
        cmap:         Nombre del mapa de color de Matplotlib.
        vmin:         Límite inferior de normalización.
        vmax:         Límite superior de normalización.
        dpi:          Resolución de salida.

    Returns:
        Ruta absoluta del archivo guardado.
    """
    output_path.parent.mkdir(parents=True, exist_ok=True)

    norm = Normalize(vmin=vmin, vmax=vmax, clip=True)
    colormap = plt.get_cmap(cmap)

    normalized = norm(np.where(np.isnan(index_array), 0.0, index_array))
    rgba: NDArray[np.floating] = colormap(normalized)

    # Transparente donde hay NaN (nube / sin datos)
    rgba[np.isnan(index_array), 3] = 0.0

    # Transparente fuera del polígono (si se provee máscara)
    if polygon_mask is not None:
        rgba[~polygon_mask, 3] = 0.0

    fig, ax = plt.subplots(figsize=(8, 8), dpi=dpi)
    ax.imshow(rgba, interpolation="nearest")
    ax.axis("off")
    fig.patch.set_alpha(0)
    ax.patch.set_alpha(0)

    plt.savefig(
        output_path,
        bbox_inches="tight",
        pad_inches=0,
        transparent=True,
        dpi=dpi,
        pil_kwargs=_PNG_SAVE_KWARGS,
    )
    plt.close(fig)
    return output_path.resolve()


def save_ndvi_png(
    ndvi_array: NDArray[np.floating],
    output_path: Path,
    *,
    polygon_mask: NDArray[np.bool_] | None = None,
    cmap: str = "RdYlGn",
    vmin: float = -1.0,
    vmax: float = 1.0,
    dpi: int = 100,
) -> Path:
    """Renderiza un array NDVI como PNG coloreado transparente para overlay.

    Args:
        ndvi_array:   Array float 2-D con valores NDVI.
        output_path:  Ruta del archivo de destino.
        polygon_mask: Máscara booleana opcional (True = dentro del polígono).
                      Cuando se provee, la imagen se recorta al borde del polígono
                      en lugar del rectángulo del bounding box.
        cmap:         Mapa de color de Matplotlib (por defecto ``"RdYlGn"``).
        vmin:         Límite inferior de normalización.
        vmax:         Límite superior de normalización.
        dpi:          Resolución de salida.

    Returns:
        Ruta absoluta del archivo guardado.
    """
    return _render_index_png(ndvi_array, output_path, polygon_mask, cmap, vmin, vmax, dpi)


def save_ndwi_png(
    ndwi_array: NDArray[np.floating],
    output_path: Path,
    *,
    polygon_mask: NDArray[np.bool_] | None = None,
    cmap: str = "RdBu",
    vmin: float = -1.0,
    vmax: float = 1.0,
    dpi: int = 100,
) -> Path:
    """Renderiza un array NDWI como PNG coloreado transparente para overlay.

    El mapa de color ``"RdBu"`` se usa por defecto: azul = NDWI alto (agua),
    rojo = NDWI bajo (tierra seca / vegetación).

    Args:
        ndwi_array:   Array float 2-D con valores NDWI.
        output_path:  Ruta del archivo de destino.
        polygon_mask: Máscara booleana opcional (True = dentro del polígono).
        cmap:         Mapa de color de Matplotlib (por defecto ``"RdBu"``).
        vmin:         Límite inferior de normalización.
        vmax:         Límite superior de normalización.
        dpi:          Resolución de salida.

    Returns:
        Ruta absoluta del archivo guardado.
    """
    return _render_index_png(ndwi_array, output_path, polygon_mask, cmap, vmin, vmax, dpi)


def save_rgb_png(
    band_array: NDArray[np.floating],
    output_path: Path,
    *,
    polygon_mask: NDArray[np.bool_] | None = None,
    dpi: int = 100,
) -> Path:
    """Renderiza un PNG de color natural (R=B04, G=B03, B=B02) transparente para overlay.

    Aplica un estiramiento por percentil 2/98 por canal para una visualización
    óptima independientemente del brillo de la escena. Los píxeles nublados
    (canal CLM ≥ 0.5) y los píxeles fuera de la máscara de polígono reciben alpha=0.

    Args:
        band_array:   Array float32 ``(filas, cols, 5)`` — B02 B03 B04 B08 CLM.
        output_path:  Ruta del PNG de destino.
        polygon_mask: Máscara booleana opcional (True = dentro del polígono).
        dpi:          Resolución de salida.

    Returns:
        Ruta absoluta del archivo guardado.
    """
    output_path.parent.mkdir(parents=True, exist_ok=True)

    # Índices de canal: B02=0 B03=1 B04=2 CLM=4
    clm = band_array[:, :, 4] >= 0.5  # máscara de nube (filas, cols) booleano

    def _stretch(ch_idx: int) -> NDArray[np.floating]:
        """Aplica estiramiento por percentil al canal especificado."""
        ch = band_array[:, :, ch_idx].astype(np.float64)
        ch = np.where(clm, np.nan, ch)
        valid = ch[~np.isnan(ch)]
        if valid.size == 0:
            return np.zeros_like(ch)
        lo, hi = float(np.nanpercentile(valid, 2)), float(np.nanpercentile(valid, 98))
        return np.clip((ch - lo) / max(hi - lo, 1e-9), 0.0, 1.0)

    r = _stretch(2)  # B04 Rojo
    g = _stretch(1)  # B03 Verde
    b = _stretch(0)  # B02 Azul

    # Construir RGBA
    rgba = np.stack([r, g, b, np.ones_like(r)], axis=-1)

    # Transparente: nubes
    rgba[clm, 3] = 0.0

    # Transparente: fuera del polígono
    if polygon_mask is not None:
        rgba[~polygon_mask, 3] = 0.0

    # NaN -> transparente
    nan_mask = np.isnan(r) | np.isnan(g) | np.isnan(b)
    rgba[nan_mask, 3] = 0.0
    rgba = np.nan_to_num(rgba, nan=0.0)

    fig, ax = plt.subplots(figsize=(8, 8), dpi=dpi)
    ax.imshow(rgba, interpolation="nearest")
    ax.axis("off")
    fig.patch.set_alpha(0)
    ax.patch.set_alpha(0)

    plt.savefig(
        output_path,
        bbox_inches="tight",
        pad_inches=0,
        transparent=True,
        dpi=dpi,
        pil_kwargs=_PNG_SAVE_KWARGS,
    )
    plt.close(fig)
    return output_path.resolve()


def save_segmentation_png(
    water_mask: NDArray[np.bool_],
    forest_mask: NDArray[np.bool_],
    output_path: Path,
    *,
    polygon_mask: NDArray[np.bool_] | None = None,
    dpi: int = 100,
) -> Path:
    """Renderiza un overlay de segmentación: agua en azul, bosque en verde, resto transparente.

    El agua tiene precedencia sobre el bosque cuando ambas máscaras se superponen.

    Args:
        water_mask:   Array booleano (True = píxel de agua).
        forest_mask:  Array booleano (True = píxel forestal/vegetación).
        output_path:  Ruta del PNG de destino.
        polygon_mask: Máscara booleana opcional (True = dentro del polígono).
        dpi:          Resolución de salida.

    Returns:
        Ruta absoluta del archivo guardado.
    """
    output_path.parent.mkdir(parents=True, exist_ok=True)

    rows, cols = water_mask.shape
    rgba = np.zeros((rows, cols, 4), dtype=np.float64)

    # Agua: azul #2196f3 con 75% de opacidad
    rgba[water_mask]  = [0.129, 0.588, 0.953, 0.75]

    # Bosque: verde #4caf50 con 75% de opacidad (el agua tiene precedencia)
    forest_only = forest_mask & ~water_mask
    rgba[forest_only] = [0.298, 0.686, 0.314, 0.75]

    # Fuera del polígono -> transparente
    if polygon_mask is not None:
        rgba[~polygon_mask] = [0.0, 0.0, 0.0, 0.0]

    fig, ax = plt.subplots(figsize=(8, 8), dpi=dpi)
    ax.imshow(rgba, interpolation="nearest")
    ax.axis("off")
    fig.patch.set_alpha(0)
    ax.patch.set_alpha(0)

    plt.savefig(
        output_path,
        bbox_inches="tight",
        pad_inches=0,
        transparent=True,
        dpi=dpi,
        pil_kwargs=_PNG_SAVE_KWARGS,
    )
    plt.close(fig)
    return output_path.resolve()
