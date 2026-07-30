from __future__ import annotations

from collections.abc import Generator

import numpy as np
import pytest
from fastapi.testclient import TestClient
from numpy.typing import NDArray

from app.core.config import Settings
from app.main import create_app
from app.models.schemas import Coordinate, Polygon


@pytest.fixture(scope="session")
def test_settings(tmp_path_factory: pytest.TempPathFactory) -> Settings:
    """Retorna una instancia de :class:`Settings` apuntando a un directorio de salida temporal."""
    out = tmp_path_factory.mktemp("outputs")
    return Settings(
        sentinelhub_client_id="",
        sentinelhub_client_secret="",
        output_dir=out,
        debug=False,
    )


@pytest.fixture(scope="session")
def client(test_settings: Settings) -> Generator[TestClient, None, None]:
    """Produce un cliente de prueba sincrónico de FastAPI."""
    app = create_app()
    with TestClient(app) as c:
        yield c


@pytest.fixture
def simple_polygon() -> Polygon:
    """Polígono rectangular."""
    return Polygon(
        coordinates=[
            Coordinate(lng=-77.05, lat=-12.05),
            Coordinate(lng=-77.00, lat=-12.05),
            Coordinate(lng=-77.00, lat=-12.00),
            Coordinate(lng=-77.05, lat=-12.00),
        ]
    )


@pytest.fixture
def synthetic_band_array() -> NDArray[np.floating]:
    """Retorna un array sintético de 5 bandas (50, 50, 5) con valores conocidos."""
    rng = np.random.default_rng(42)
    blue  = rng.uniform(0.03, 0.15, size=(50, 50)).astype(np.float32)
    green = rng.uniform(0.05, 0.20, size=(50, 50)).astype(np.float32)
    red   = rng.uniform(0.05, 0.25, size=(50, 50)).astype(np.float32)
    nir   = rng.uniform(0.20, 0.60, size=(50, 50)).astype(np.float32)
    clm   = np.zeros((50, 50), dtype=np.float32)  # todo despejado
    return np.stack([blue, green, red, nir, clm], axis=-1)


@pytest.fixture
def band_array_with_clouds(
    synthetic_band_array: NDArray[np.floating],
) -> NDArray[np.floating]:
    """Array de bandas donde el bloque superior-izquierdo 10×10 tiene nubes (CLM=1)."""
    arr = synthetic_band_array.copy()
    arr[:10, :10, -1] = 1.0   # CLM=1 (nube)
    return arr


@pytest.fixture
def uniform_ndvi_array() -> NDArray[np.floating]:
    """Array NDVI uniforme con valor 0.5 en todos los píxeles."""
    return np.full((30, 30), 0.5, dtype=np.float64)


@pytest.fixture
def uniform_ndwi_array() -> NDArray[np.floating]:
    """Array NDWI uniforme con valor -0.3 en todos los píxeles (vegetación típica)."""
    return np.full((30, 30), -0.3, dtype=np.float64)
