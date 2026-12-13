# Procesamiento de imágenes satelitales: NDVI + NDWI

<p align="right">
  🌐 <b>Select Language:</b>
  <br>
  <br>
  <a href="README.md"><img src="https://img.shields.io/badge/lang-español-red.svg" alt="Español"></a>
  <a>&nbsp;</a>
  <a href="README.en.md"><img src="https://img.shields.io/badge/lang-english-blue.svg" alt="English"></a>
</p>

---

## Descripción

Aplicación web para analizar imágenes satelitales Sentinel-2 a partir de un polígono dibujado sobre un mapa interactivo. El sistema descarga automáticamente la mejor imagen disponible, calcula Normalized Difference Vegetation Index (NDVI) y Normalized Difference Water Index (NDWI), y visualiza los resultados junto con sus estadísticas correspondientes para facilitar el monitoreo de vegetación y cuerpos de agua.


## Demo

![Demo](./frontend/sample.gif)


## Funcionalidades

- Dibujar un polígono sobre un mapa interactivo.
- Descargar automáticamente la mejor imagen Sentinel-2 disponible.
- Calcular NDVI, NDWI y sus estadísticas.
- Segmentar capas de vegetación y cuerpos de agua.
- Visualizar los resultados proyectados sobre el mapa.


## Casos de uso

- Monitoreo de vegetación en parcelas agrícolas.
- Detección de cuerpos de agua en zonas de interés.
- Exploración rápida de cambios visuales en imágenes satelitales.
- Prototipado de herramientas geoespaciales con interfaz web.


## Stack tecnológico

| Categoría | Tecnologías | Uso en el proyecto |
|---|---|---|
| Backend | FastAPI, Uvicorn | Desarrollo de la API y ejecución del servicio web |
| Cálculo numérico | NumPy | Procesamiento y análisis numérico de datos satelitales |
| Procesamiento de imágenes | Matplotlib | Generación de resultados visuales |
| Geoespacial | Shapely, Rasterio | Manejo de geometrías, lectura de ráster y operaciones espaciales |
| Proveedor satelital | Sentinel Hub | Búsqueda y descarga de imágenes Sentinel-2 |
| Calidad y pruebas | Pytest, Ruff | Pruebas automatizadas, cobertura y linting |
| Entorno y empaquetado | uv | Gestión de dependencias, entorno y empaquetado |


## Arquitectura del flujo

1. El usuario dibuja un polígono sobre el mapa.
2. La aplicación valida la geometría y prepara el área de interés.
3. Sentinel Hub busca y descarga la mejor imagen disponible.
4. Se calculan NDVI y NDWI sobre el área seleccionada.
5. Se generan estadísticas y capas procesadas.
6. Los resultados se visualizan en la interfaz web.


## Estructura del proyecto

```bash
app/
├── main.py                 # App (FastAPI)
├── api/routes.py           # Endpoints HTTP
├── core/{config, exceptions}.py
├── models/schemas.py       # Esquemas Pydantic
├── services/
│   ├── sentinel_service.py # Sentinel Hub: búsqueda y descarga de imágenes satelitales
│   ├── indices_service.py  # Cálculo de NDVI y NDWI dentro del polígono
│   └── pipeline.py         # Orquestación del pipeline
└── utils/{geometry, image_utils, cleanup}.py
tests/
├── conftest.py             # Fixtures compartidos
├── unit/                   # Tests unitarios (geometry, ndvi, schemas, images)
└── integration/            # Tests de API HTTP
frontend/
├── index.html              # SPA: estructura y contenido
├── app.css                 # Estilos de la interfaz
├── app.js                  # Lógica del mapa, formulario y resultados
└── sample.gif              # Demostración animada
```


## Requisitos

- Python 3.10 o superior.
- `uv` instalado.
- Credenciales de Sentinel Hub configuradas en `.env`.


## Instalación

1. Instalar el gestor `uv` si es necesario.

   **macOS y Linux:**
   ```bash
   curl -LsSf https://astral.sh/uv/install.sh | sh
   ```

   **Windows:**
   ```powershell
   powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
   ```

2. Crear el archivo de variables de entorno:

   ```bash
   cp .env.example .env
   ```

3. Configurar las credenciales de Copernicus (CDSE) en `.env`. Revisar las configuraciones opcionales.

4. Instalar dependencias:

   ```bash
   uv sync --frozen
   ```


## Uso

1. Activar el entorno virtual.

   **macOS y Linux:**
   ```bash
   source .venv/bin/activate
   ```

   **Windows:**
   ```powershell
   .venv\Scripts\Activate.ps1
   ```

2. Ejecutar la aplicación:

   ```bash
   uv run uvicorn app.main:app
   ```

3. Abrir en el navegador:

   ```bash
   http://localhost:8000
   ```


## Tests

Ejecutar las pruebas y validaciones de calidad con el entorno virtual activo:

```bash
uv run pytest
uv run pytest tests/unit/ -v
uv run ruff check app/ tests/
```
