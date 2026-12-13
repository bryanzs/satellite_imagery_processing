"""Tests para la purga de archivos del directorio de salidas."""

from __future__ import annotations

import os
import time
from pathlib import Path

from app.utils.cleanup import cleanup_old_outputs


def _create_file(path: Path, age_hours: float) -> None:
    """Crea un archivo y ajusta su mtime para simular antigüedad."""
    path.write_bytes(b"contenido")
    timestamp = time.time() - age_hours * 3600
    os.utime(path, (timestamp, timestamp))


class TestCleanupOldOutputs:
    """Tests para :func:`cleanup_old_outputs`."""

    def test_elimina_archivos_antiguos(self, tmp_path: Path) -> None:
        old = tmp_path / "raw_viejo.tif"
        _create_file(old, age_hours=48)

        removed = cleanup_old_outputs(tmp_path, max_age_hours=24)

        assert removed == 1
        assert not old.exists()

    def test_conserva_archivos_recientes(self, tmp_path: Path) -> None:
        recent = tmp_path / "ndvi_nuevo.png"
        _create_file(recent, age_hours=1)

        removed = cleanup_old_outputs(tmp_path, max_age_hours=24)

        assert removed == 0
        assert recent.exists()

    def test_mezcla_de_antiguos_y_recientes(self, tmp_path: Path) -> None:
        old = tmp_path / "viejo.png"
        recent = tmp_path / "reciente.png"
        _create_file(old, age_hours=30)
        _create_file(recent, age_hours=2)

        removed = cleanup_old_outputs(tmp_path, max_age_hours=24)

        assert removed == 1
        assert not old.exists()
        assert recent.exists()

    def test_cero_desactiva_la_purga(self, tmp_path: Path) -> None:
        old = tmp_path / "viejo.png"
        _create_file(old, age_hours=100)

        assert cleanup_old_outputs(tmp_path, max_age_hours=0) == 0
        assert old.exists()

    def test_directorio_inexistente_no_falla(self, tmp_path: Path) -> None:
        assert cleanup_old_outputs(tmp_path / "no-existe", 24) == 0

    def test_ignora_subdirectorios(self, tmp_path: Path) -> None:
        subdir = tmp_path / "sub"
        subdir.mkdir()
        old_timestamp = time.time() - 48 * 3600
        os.utime(subdir, (old_timestamp, old_timestamp))

        assert cleanup_old_outputs(tmp_path, max_age_hours=24) == 0
        assert subdir.exists()
