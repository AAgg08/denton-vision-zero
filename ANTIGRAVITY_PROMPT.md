# Antigravity Build Prompt — Denton Vision Zero

Paste this into Antigravity after opening the `denton-vision-zero` folder:

---

Build a local-first civic data science web app in Python (`uv`, `duckdb`, `polars`, `geopandas`, `scikit-learn`, `streamlit`, `pydeck`, `plotly`) for **Denton, Texas Vision Zero Traffic Safety**.

### 1. Data Ingestion (`src/ingest.py`)
- Fetch monthly **Traffic Closed Cases** CSVs from the City of Denton Open Data CKAN API (`https://data.cityofdenton.com/api/3/action/package_show?id=traffic-closed-cases`) and store them in a local DuckDB database (`data/denton_safety.duckdb`).
- Normalize violation descriptions (`cod_desc1`) into risk categories: **Speeding**, **Right-of-Way / Failure to Yield**, **Traffic Control / Red Light**, **Unsafe Lane Change**, and **Other/Administrative**.
- Support loading a local **TxDOT CRIS crash CSV export** (`data/raw/txdot_cris_denton.csv`) so crashes and citations can be analyzed side by side.
- Cache geocoded street/block locations locally in DuckDB so repeated runs are instant and $0-cost.

### 2. Spatial & Temporal Modeling (`src/model.py`)
- Compute hourly and day-of-week risk profiles by violation type and road corridor (e.g., I-35E, US-380 / University Dr, Loop 288, UNT campus perimeter).
- Run spatial hotspot clustering (DBSCAN / HDBSCAN or Kernel Density Estimation on projected coordinates) to rank the top 15 high-risk corridors/intersections.
- Benchmark findings against Denton's published Vision Zero baseline (9.4% of roadway miles = 66.9% of fatal/injury crashes).

### 3. Interactive Streamlit App (`src/app.py`)
- **Map View (`pydeck`):** Interactive 3D/heatmap layer of Denton hotspots with filters for violation category, time of day, day of week, and date range.
- **Corridor Leaderboard:** Top 15 corridors with crash/citation counts, peak danger hours, and dominant violation types.
- **Time-of-Day & Policy Simulator:** Interactive chart showing when high-severity violations spike (e.g., late-night vs. school/commute peaks) plus an exportable CSV/Markdown brief for City of Denton Vision Zero feedback.

### Constraints
- Keep everything 100% local and $0-cost (no paid APIs).
- Add clear docstrings, type hints, and `pytest` unit tests for data cleaning and risk categorization.
