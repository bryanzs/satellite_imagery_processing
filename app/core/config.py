"""Gestión de configuración de la aplicación."""

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Configuración de la aplicación cargada desde variables de entorno."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
    )

    # Credenciales de Sentinel Hub
    sentinelhub_client_id: str = Field(default="", description="OAuth Client ID de Sentinel Hub")
    sentinelhub_client_secret: str = Field(default="", description="OAuth Client Secret de Sentinel Hub")

    # Configuración de la API
    api_title: str = "Procesamiento digital de imágenes satelitales multiespectrales"
    api_description: str = "Procesamiento de imágenes satelitales de Sentinel-2: análisis NDVI y NDWI"
    api_version: str = "0.4.0"
    debug: bool = Field(default=False)

    # Valores por defecto del procesamiento
    default_cloud_coverage: float = Field(default=20.0, ge=0.0, le=100.0)
    default_resolution: int = Field(default=10, ge=10, le=60)
    max_area_km2: float = Field(default=100.0, description="Área máxima permitida del AOI en km²")

    # Almacenamiento de resultados
    output_dir: Path = Field(default=Path("outputs"))

    def ensure_output_dir(self) -> None:
        """Crea el directorio de salida si no existe."""
        self.output_dir.mkdir(parents=True, exist_ok=True)


@lru_cache
def get_settings() -> Settings:
    """Retorna la configuración de la aplicación en caché."""
    return Settings()
