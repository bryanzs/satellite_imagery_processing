"""Módulos principales: configuración y excepciones."""

from app.core.config import Settings, get_settings
from app.core.exceptions import (
    AreaTooLargeError,
    CredentialsNotConfiguredError,
    InvalidGeometryError,
    MaskError,
    NDVIComputationError,
    NDWIComputationError,
    NoImagesFoundError,
    SentinelNDVIError,
    TIFFNotFoundError,
)

__all__ = [
    "Settings",
    "get_settings",
    "SentinelNDVIError",
    "InvalidGeometryError",
    "AreaTooLargeError",
    "NoImagesFoundError",
    "NDVIComputationError",
    "NDWIComputationError",
    "MaskError",
    "TIFFNotFoundError",
    "CredentialsNotConfiguredError",
]
