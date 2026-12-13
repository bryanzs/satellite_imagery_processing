from __future__ import annotations

import logging
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.staticfiles import StaticFiles

from app.api.routes import router
from app.core.config import Settings, get_settings
from app.utils.cleanup import cleanup_old_outputs

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(name)s – %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)

logger = logging.getLogger(__name__)

# Cabeceras de seguridad aplicadas a todas las respuestas.
_SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "Permissions-Policy": "geolocation=(self), camera=(), microphone=(), payment=(), usb=()",
    "Cross-Origin-Opener-Policy": "same-origin",
    "X-Permitted-Cross-Domain-Policies": "none",
}

# La SPA solo carga scripts propios y librerías fijadas por SRI desde estos CDN.
# 'unsafe-inline' en style-src es necesario por los atributos style de la SPA y Leaflet.
_CONTENT_SECURITY_POLICY = "; ".join(
    (
        "default-src 'self'",
        "base-uri 'self'",
        "object-src 'none'",
        "frame-ancestors 'none'",
        "form-action 'self'",
        "script-src 'self' https://cdnjs.cloudflare.com https://cdn.jsdelivr.net",
        "style-src 'self' 'unsafe-inline' https://cdnjs.cloudflare.com "
        "https://cdn.jsdelivr.net https://fonts.googleapis.com",
        "font-src 'self' https://fonts.gstatic.com",
        "img-src 'self' data: blob: https://*.google.com https://*.googleapis.com "
        "https://*.gstatic.com https://cdnjs.cloudflare.com https://cdn.jsdelivr.net",
        "connect-src 'self'",
        "worker-src 'self' blob:",
        "manifest-src 'self'",
    )
)

_CACHE_CONTROL_BY_SUFFIX = {
    ".html": "no-cache",
    ".css": "public, max-age=86400",
    ".js": "public, max-age=86400",
    ".ico": "public, max-age=604800",
    ".png": "public, max-age=3600",
    ".gif": "public, max-age=604800",
}


def _cache_control_for(path: str) -> str:
    """Devuelve la política de caché adecuada para una ruta HTTP."""
    if path.startswith("/api/"):
        return "no-store"
    if path.startswith("/outputs/"):
        return "public, max-age=3600"
    return _CACHE_CONTROL_BY_SUFFIX.get(Path(path).suffix.lower(), "no-cache")


def create_app(settings: Settings | None = None) -> FastAPI:
    """Crea y configura la aplicación FastAPI.

    Args:
        settings: Configuración explícita. Si se omite, se usa
                  :func:`app.core.config.get_settings`.

    Returns:
        Instancia :class:`FastAPI` configurada.
    """
    explicit_settings = settings is not None
    settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncGenerator[None, None]:
        """Purga los resultados antiguos al arrancar el servidor."""
        cleanup_old_outputs(settings.output_dir, settings.output_retention_hours)
        yield

    app = FastAPI(
        title=settings.api_title,
        description=settings.api_description,
        version=settings.api_version,
        docs_url="/docs",
        redoc_url="/redoc",
        lifespan=lifespan,
    )

    if explicit_settings:
        # Mantiene coherentes las dependencias y el montaje de archivos en tests.
        app.dependency_overrides[get_settings] = lambda: settings

    # CORS solo se habilita para orígenes configurados explícitamente.
    if settings.cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=settings.cors_origins,
            allow_credentials=False,
            allow_methods=["GET", "POST"],
            allow_headers=["Content-Type"],
            max_age=600,
        )

    app.add_middleware(GZipMiddleware, minimum_size=1024)

    @app.middleware("http")
    async def add_security_and_cache_headers(request: Request, call_next):
        """Añade cabeceras de seguridad y caché a cada respuesta."""
        response = await call_next(request)

        for header, value in _SECURITY_HEADERS.items():
            response.headers.setdefault(header, value)
        response.headers.setdefault("Content-Security-Policy", _CONTENT_SECURITY_POLICY)
        response.headers.setdefault(
            "Cache-Control", _cache_control_for(request.url.path)
        )

        if request.url.scheme == "https":
            response.headers.setdefault(
                "Strict-Transport-Security", "max-age=31536000; includeSubDomains"
            )

        return response

    app.include_router(router)

    # Archivos estáticos: sirve los PNG/TIFF generados y el frontend Single Page App
    settings.ensure_output_dir()
    app.mount("/outputs", StaticFiles(directory=str(settings.output_dir)), name="outputs")

    frontend_dir = Path(__file__).parent.parent / "frontend"
    if frontend_dir.exists():
        app.mount("/", StaticFiles(directory=str(frontend_dir), html=True), name="frontend")

    logger.info("Sentinel NDVI API v%s iniciada.", settings.api_version)
    return app


app = create_app()
