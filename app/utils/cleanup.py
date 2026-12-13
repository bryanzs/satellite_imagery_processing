"""Purga de archivos temporales generados en el directorio de salidas."""

from __future__ import annotations

import logging
import time
from pathlib import Path

logger = logging.getLogger(__name__)


def cleanup_old_outputs(
    output_dir: Path,
    max_age_hours: float,
    *,
    now: float | None = None,
) -> int:
    """Elimina los archivos de ``output_dir`` más antiguos que ``max_age_hours``.

    Solo se consideran archivos regulares; los subdirectorios se dejan intactos.
    Un valor de ``max_age_hours`` menor o igual a cero desactiva la purga.

    Args:
        output_dir:    Directorio donde se almacenan los resultados generados.
        max_age_hours: Edad máxima permitida, en horas.
        now:           Marca de tiempo de referencia (epoch). Útil en tests.

    Returns:
        Número de archivos eliminados.
    """
    if max_age_hours <= 0:
        return 0

    cutoff = (time.time() if now is None else now) - max_age_hours * 3600
    removed = 0

    try:
        entries = list(output_dir.iterdir())
    except FileNotFoundError:
        return 0

    for entry in entries:
        try:
            if not entry.is_file() or entry.stat().st_mtime >= cutoff:
                continue
            entry.unlink()
            removed += 1
        except OSError as exc:  # pragma: no cover - errores de permisos/IO
            logger.warning("No se pudo eliminar %s: %s", entry, exc)

    if removed:
        logger.info(
            "Purgados %d archivo(s) de salida con más de %.1f hora(s).",
            removed,
            max_age_hours,
        )
    return removed
