# Satellite Imagery Processing: NDVI + NDWI

<p align="right">
  🌐 <b>Select Language:</b>
  <br>
  <br>
  <a href="README.md"><img src="https://img.shields.io/badge/lang-español-red.svg" alt="Español"></a>
  <a>&nbsp;</a>
  <a href="README.en.md"><img src="https://img.shields.io/badge/lang-english-blue.svg" alt="English"></a>
</p>

---


## Description

Web application for analyzing Sentinel-2 satellite imagery based on a polygon drawn on an interactive map. The system automatically downloads the best available image, computes Normalized Difference Vegetation Index (NDVI) and Normalized Difference Water Index (NDWI), and displays the results together with their respective statistics to support vegetation and water monitoring.


## Demo

![Demo](./frontend/sample.gif)


## Features

- Draw a polygon on an interactive map.
- Automatically download the best available Sentinel-2 image.
- Compute NDVI, NDWI, and summary statistics.
- Segment vegetation and water layers.
- Visualize the results projected on the map.


## Use cases

- Monitoring vegetation in agricultural plots.
- Detecting water bodies in areas of interest.
- Quickly exploring visual changes in satellite imagery.
- Prototyping geospatial tools with a web interface.


## Tech stack

| Category | Technologies | Project usage |
|---|---|---|
| Backend | FastAPI, Uvicorn | API development and web service runtime |
| Numerical computing | NumPy | Processing and analyzing satellite data |
| Image processing | Matplotlib | Visualizing and generating output images |
| Geospatial | Shapely, Rasterio | Geometry handling, raster reading, and spatial operations |
| Satellite provider | Sentinel Hub | Searching and downloading Sentinel-2 imagery |
| Quality and testing | Pytest, Ruff | Automated testing, coverage, and linting |
| Environment and packaging | uv | Dependency management, environment handling, and packaging |


## Workflow

1. The user draws a polygon on the map.
2. The application validates the geometry and prepares the area of interest.
3. Sentinel Hub searches for and downloads the best available image.
4. NDVI and NDWI are computed over the selected area.
5. Statistics and processed layers are generated.
6. The results are displayed in the web interface.


## Project structure

```bash
app/
├── main.py                 # FastAPI app
├── api/routes.py           # HTTP endpoints
├── core/{config, exceptions}.py
├── models/schemas.py       # Pydantic schemas
├── services/
│   ├── sentinel_service.py # Sentinel Hub image search and download
│   ├── indices_service.py  # NDVI and NDWI computation within the polygon
│   └── pipeline.py         # Pipeline orchestration
└── utils/{geometry, image_utils, cleanup}.py
tests/
├── conftest.py             # Shared fixtures
├── unit/                   # Unit tests (geometry, ndvi, schemas, images)
└── integration/            # HTTP API tests
frontend/
├── index.html              # SPA: structure and content
├── app.css                 # Interface styles
├── app.js                  # Map, form and results logic
└── sample.gif              # Animated demo
```


## Requirements

- Python 3.10 or higher.
- `uv` installed.
- Sentinel Hub credentials configured in `.env`.


## Installation

1. Install `uv` if needed.

   **macOS and Linux:**
   ```bash
   curl -LsSf https://astral.sh/uv/install.sh | sh
   ```

   **Windows:**
   ```powershell
   powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
   ```

2. Create the environment file:

   ```bash
   cp .env.example .env
   ```

3. Set up your Copernicus (CDSE) credentials in `.env`. Take a look at the optional settings.

4. Install dependencies:

   ```bash
   uv sync --frozen
   ```


## Usage

1. Activate the virtual environment.

   **macOS and Linux:**
   ```bash
   source .venv/bin/activate
   ```

   **Windows:**
   ```powershell
   .venv\Scripts\Activate.ps1
   ```

2. Run the application:

   ```bash
   uv run uvicorn app.main:app
   ```

3. Open it in your browser:

   ```bash
   http://localhost:8000
   ```


## Tests

```bash
uv run pytest
uv run pytest tests/unit/ -v
uv run ruff check app/ tests/
```
