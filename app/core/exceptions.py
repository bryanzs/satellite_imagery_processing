"""Excepciones personalizadas de la aplicación."""


class SentinelNDVIError(Exception):
    """Excepción base de la aplicación."""


class InvalidGeometryError(SentinelNDVIError):
    """Se lanza cuando la geometría del polígono proporcionado es inválida."""


class AreaTooLargeError(SentinelNDVIError):
    """Se lanza cuando el área del AOI supera el máximo configurado."""


class ImageDownloadError(SentinelNDVIError):
    """Se lanza cuando la descarga de la imagen satelital falla."""


class NoImagesFoundError(SentinelNDVIError):
    """Se lanza cuando ninguna imagen cumple los criterios de búsqueda."""


class NDVIComputationError(SentinelNDVIError):
    """Se lanza cuando el cálculo del NDVI encuentra un error."""


class NDWIComputationError(SentinelNDVIError):
    """Se lanza cuando el cálculo del NDWI encuentra un error."""


class MaskError(SentinelNDVIError):
    """Se lanza cuando el recorte al polígono con rasterio falla."""


class TIFFNotFoundError(SentinelNDVIError):
    """Se lanza cuando el archivo GeoTIFF de una sesión no existe."""


class CredentialsNotConfiguredError(SentinelNDVIError):
    """Se lanza cuando las credenciales de Sentinel Hub no están configuradas."""
