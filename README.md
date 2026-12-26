# Denton Vision Zero Explorer

[![CI](https://github.com/AAgg08/denton-vision-zero/actions/workflows/ci.yml/badge.svg)](https://github.com/AAgg08/denton-vision-zero/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)](https://www.python.org/downloads/)

An open-source civic data science explorer analyzing traffic citations, crash hotspots, and High-Injury Network corridors in **Denton, Texas**—built to benchmark against the [City of Denton Vision Zero Action Plan](https://engage.zencity.io/discussdenton/en-US/projects/denton-vision-zero-action-plan-pt0) (where **9.4%** of roadways account for **66.9%** of fatal and injury crashes).

## Features

- **Live Public Data Ingestion (`src/ingest.py`)**
  - Pulls monthly **City of Denton Traffic Closed Cases** from the CKAN Open Data Portal with automatic `datastore_search` API fallback when direct CSV downloads return HTTP 403.
  - Supports optional local **TxDOT CRIS** crash CSV ingestion for combining enforcement records with crash severity data.
  - Stores normalized records in a local SQLite database for fast offline analytics.
- **Corridor Risk Analytics & Brief Export (`src/model.py`)**
  - Classifies violations into safety risk categories (Speeding, Right-of-Way / Failure to Yield, Traffic Control / Red Light, Unsafe Lane / Driving).
  - Tags addresses and descriptions to key Denton corridors (e.g., `I-35E / I-35`, `US-380 / University Dr`, `McKinney St / Sherman Dr`).
  - Generates KPI summaries, monthly trends, peak-hour distributions, and downloadable **Markdown** / **CSV** Vision Zero policy briefs.
- **Two Dashboard Interfaces**
  - **Midnight Explorer (`src/api.py` + `web/index.html`)**: Zero-build FastAPI backend serving live JSON analytics and a dark-mode interactive dashboard.
  - **Streamlit Explorer (`src/app.py`)**: Interactive Python notebook-style explorer with Plotly charts and CSV downloads.

## Real Data Sources

- **City of Denton Traffic Closed Cases & Violations (CKAN):** https://data.cityofdenton.com/dataset/traffic-closed-cases
- **City of Denton GIS Boundaries (Shapefiles):** https://data.cityofdenton.com/dataset
- **TxDOT Crash Records Information System (CRIS):** https://www.txdot.gov/data-maps/crash-reports-records/crash-data-analysis-statistics.html
- **TxDOT Roadways & Speed Limits (GIS):** https://gis-txdot.opendata.arcgis.com/

## Project Structure

```text
denton-vision-zero/
├── .github/
│   ├── ISSUE_TEMPLATE/     # Bug report and feature request templates
│   ├── workflows/ci.yml    # Automated ruff + pytest CI (Python 3.11, 3.12)
│   └── pull_request_template.md
├── src/
│   ├── api.py              # FastAPI server and analytics/export endpoints
│   ├── app.py              # Interactive Streamlit dashboard
│   ├── ingest.py           # CKAN & TxDOT CRIS ingestion into SQLite
│   └── model.py            # Corridor tagging, KPIs, and policy briefs
├── tests/
│   ├── test_ingest.py      # Ingestion, analytics, and API integration tests
│   └── test_edge_cases.py  # Empty DB, validation, and refresh tests
├── web/
│   └── index.html          # Zero-build Midnight Explorer frontend
├── CHANGELOG.md
├── CODE_OF_CONDUCT.md
├── CONTRIBUTING.md
├── LICENSE
└── pyproject.toml
```

## Quick Start

### 1. Install Dependencies

Using [`uv`](https://docs.astral.sh/uv/):

```bash
uv sync --extra dev
```

Or with `pip`:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

### 2. Ingest Data & Launch

**FastAPI + Midnight Explorer:**

```bash
python src/ingest.py
uvicorn src.api:app --reload
```

Then open `http://127.0.0.1:8000` (interactive OpenAPI docs at `http://127.0.0.1:8000/docs`).

**Streamlit Explorer:**

```bash
streamlit run src/app.py
```

## API Endpoints

| Method | Endpoint | Description |
| --- | --- | --- |
| `GET` | `/` | Serves the Midnight Explorer dashboard (`web/index.html`) |
| `GET` | `/api/summary` | Returns KPIs, risk-category counts, monthly trends, and peak hours |
| `GET` | `/api/corridors?q=` | Returns corridor leaderboard filtered by corridor, ZIP (`762xx`), or violation |
| `GET` | `/api/brief?format=md\|csv` | Downloads a generated Vision Zero Policy Brief in Markdown or CSV |
| `POST` | `/api/refresh?limit=12` | Triggers live ingestion from City of Denton CKAN + optional TxDOT CRIS CSV |

## Testing & Linting

```bash
ruff check src tests
pytest -v
```

## Roadmap

- [ ] Geocoding pipeline with spatial joins against Denton roadway centerlines
- [ ] HDBSCAN / KDE crash hotspot clustering overlay on corridor map
- [ ] Automated scheduled data snapshot validation
- [ ] Equity & school-zone proximity indicators using U.S. Census tracts

## Contributing

Contributions are very welcome! Please read [CONTRIBUTING.md](CONTRIBUTING.md) and our [Code of Conduct](CODE_OF_CONDUCT.md) before opening a pull request.

## License

This project is licensed under the [MIT License](LICENSE).
