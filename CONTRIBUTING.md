# Contributing to Denton Vision Zero

Thank you for your interest in improving traffic safety transparency and civic data tooling for Denton, Texas!

## Getting Started

1. Fork the repository and clone your fork:
   ```bash
   git clone https://github.com/<your-username>/denton-vision-zero.git
   cd denton-vision-zero
   ```
2. Set up the environment:
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   pip install -e ".[dev]"
   ```
   Or with `uv`:
   ```bash
   uv sync --extra dev
   ```
3. Run the tests:
   ```bash
   pytest -q
   ```

## How to Contribute

- **Bug Reports:** Use the Bug Report issue template and include steps to reproduce, expected behavior, and any relevant logs or dataset filenames.
- **Feature Requests:** Open a Feature Request issue to discuss ideas before submitting large pull requests (especially new data sources or spatial models).
- **Pull Requests:**
  - Create a focused branch (`feat/...`, `fix/...`, `docs/...`, or `test/...`).
  - Add or update tests in `tests/` for behavioral changes.
  - Ensure `pytest` and `ruff check .` pass locally before opening your PR.
  - Keep commits clear and descriptive (e.g., `fix: handle missing ZIP codes in CRIS CSV parser`).

## Data Ethics & Attribution

- Always cite upstream public data sources (City of Denton Open Data Portal, TxDOT CRIS).
- Do not commit raw downloaded datasets or personally identifiable information (PII) to the repository.
