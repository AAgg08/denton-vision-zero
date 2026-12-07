# Denton Vision Zero: Traffic Safety & High-Injury Corridor Explorer

A MacBook-first civic data science project analyzing traffic citations, crash hotspots, and high-injury corridors in Denton, Texas—built to benchmark against the [City of Denton Vision Zero Action Plan](https://engage.zencity.io/discussdenton/en-US/projects/denton-vision-zero-action-plan-pt0) (where 9.4% of roadways account for 66.9% of fatal and injury crashes).

## Real Data Sources
- **City of Denton Traffic Closed Cases & Violations (CSV):** https://data.cityofdenton.com/dataset/traffic-closed-cases
- **City of Denton GIS Boundaries (Shapefiles):** https://data.cityofdenton.com/dataset
- **TxDOT Crash Records Information System (CRIS Query / CSV):** https://www.txdot.gov/data-maps/crash-reports-records/crash-data-analysis-statistics.html
- **TxDOT Roadways & Speed Limits (GIS):** https://gis-txdot.opendata.arcgis.com/

## Local Stack (Zero-Cost, Apple Silicon Ready)
- **Data & Spatial:** `duckdb`, `polars`, `geopandas`, `shapely`, `scikit-learn` (HDBSCAN / KDE hotspot clustering)
- **Dashboard:** `streamlit`, `pydeck`, `plotly`
- **Package Manager:** `uv`

## Quick Start
```bash
uv sync
uv run python src/ingest.py
uv run streamlit run src/app.py
```
