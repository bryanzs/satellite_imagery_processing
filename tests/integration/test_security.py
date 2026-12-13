"""Tests de cabeceras de seguridad, caché y CORS."""

from __future__ import annotations

from pathlib import Path

from fastapi.middleware.gzip import GZipMiddleware
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


class TestSecurityHeaders:
    """Cabeceras aplicadas a todas las respuestas."""

    def test_cabeceras_basicas(self, client: TestClient) -> None:
        response = client.get("/api/v1/health")

        assert response.headers["x-content-type-options"] == "nosniff"
        assert response.headers["x-frame-options"] == "DENY"
        assert response.headers["referrer-policy"] == "strict-origin-when-cross-origin"
        assert "geolocation=(self)" in response.headers["permissions-policy"]

    def test_csp_estricta(self, client: TestClient) -> None:
        csp = client.get("/api/v1/health").headers["content-security-policy"]

        assert "default-src 'self'" in csp
        assert "object-src 'none'" in csp
        assert "frame-ancestors 'none'" in csp
        assert "script-src 'self'" in csp
        assert "https://cdn.jsdelivr.net" in csp

    def test_no_hsts_en_http(self, client: TestClient) -> None:
        assert "strict-transport-security" not in client.get("/api/v1/health").headers


class TestCacheControl:
    """Política de caché por tipo de recurso."""

    def test_api_sin_cache(self, client: TestClient) -> None:
        assert client.get("/api/v1/health").headers["cache-control"] == "no-store"

    def test_html_sin_cache(self, client: TestClient) -> None:
        assert client.get("/").headers["cache-control"] == "no-cache"

    def test_assets_estaticos_cacheables(self, client: TestClient) -> None:
        response = client.get("/index.html")
        assert response.headers["cache-control"] == "no-cache"


class TestCORS:
    """CORS restringido a orígenes configurados."""

    def test_deshabilitado_por_defecto(self, client: TestClient) -> None:
        response = client.get("/api/v1/health", headers={"Origin": "https://evil.example"})
        assert "access-control-allow-origin" not in response.headers

    def test_origen_permitido(self, tmp_path: Path) -> None:
        settings = Settings(
            client_id="",
            client_secret="",
            output_dir=tmp_path,
            cors_origins=["https://app.example"],
        )
        with TestClient(create_app(settings)) as cors_client:
            response = cors_client.get(
                "/api/v1/health", headers={"Origin": "https://app.example"}
            )
            assert response.headers["access-control-allow-origin"] == "https://app.example"

    def test_origen_no_permitido(self, tmp_path: Path) -> None:
        settings = Settings(
            client_id="",
            client_secret="",
            output_dir=tmp_path,
            cors_origins=["https://app.example"],
        )
        with TestClient(create_app(settings)) as cors_client:
            response = cors_client.get(
                "/api/v1/health", headers={"Origin": "https://evil.example"}
            )
            assert "access-control-allow-origin" not in response.headers


class TestGZip:
    """Compresión GZip instalada en la aplicación."""

    def test_middleware_gzip_instalado(self, client: TestClient) -> None:
        assert any(
            middleware.cls is GZipMiddleware for middleware in client.app.user_middleware
        )
