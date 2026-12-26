# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.2.0] - 2026-12-26

### Added
- MIT open-source license (`LICENSE`).
- GitHub Actions CI workflow (`.github/workflows/ci.yml`) running `pytest` and `ruff`.
- Community health documentation: `CONTRIBUTING.md`, `CODE_OF_CONDUCT.md`, issue templates, and PR template.
- Expanded `README.md` with architecture overview, FastAPI endpoint reference, and project roadmap.
- Additional edge-case tests in `tests/test_edge_cases.py` covering empty DB responses, format validation, CSV exports, and refresh orchestration.

### Changed
- Aligned package version in `pyproject.toml` (`0.2.0`) with the FastAPI application version in `src/api.py`.
- Added optional `dev` dependency group (`ruff`) and project metadata URLs in `pyproject.toml`.

## [0.1.0] - 2026-12-06

### Added
- Initial release of Denton Vision Zero Explorer (`Midnight` UI).
- City of Denton CKAN traffic citation ingestion with `datastore_search` fallback and optional TxDOT CRIS crash CSV loader (`src/ingest.py`).
- Corridor tagging, KPI/trend analytics, and Markdown/CSV policy brief generation (`src/model.py`).
- FastAPI backend (`src/api.py`) and zero-build web dashboard (`web/index.html`).
- Interactive Streamlit explorer (`src/app.py`).
- Initial unit and API test suite (`tests/test_ingest.py`).
