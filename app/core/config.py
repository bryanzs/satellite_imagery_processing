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

    # Credenciales de Copernicus Data Space Ecosystem (CDSE)
    client_id: str = Field(default="", description="OAuth Client ID de CDSE")
    client_secret: str = Field(default="", description="OAuth Client Secret de CDSE")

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
    output_retention_hours: float = Field(
        default=24.0,
        ge=0.0,
        description="Horas antes de purgar los archivos de salida (0 = nunca)",
    )

    # CORS: vacío significa que solo se permite el mismo origen
    cors_origins: list[str] = Field(
        default_factory=list,
        description="Orígenes permitidos para peticiones CORS",
    )

    def ensure_output_dir(self) -> None:
        """Crea el directorio de salida si no existe."""
        self.output_dir.mkdir(parents=True, exist_ok=True)


@lru_cache
def get_settings() -> Settings:
    """Retorna la configuración de la aplicación en caché."""
    return Settings()
