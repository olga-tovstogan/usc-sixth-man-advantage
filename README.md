# USC Sixth Man Advantage

**Live dashboard:** https://dn352fcgrgadryczwiyrvm.streamlit.app/ (deployed from `olga-dashboard`)

Development project for the November 2026 USC Sports Data Analytics Case Competition. The objective is one coach-ready decision tool for evaluating substitute players using only the supplied play-by-play data.

## Status

Working branch: `olga-dashboard`. Teammates: see [CONTRIBUTING.md](CONTRIBUTING.md) for setup, structure and the pull-request workflow. The full 2025-26 pipeline, central metric, win-probability leverage layer and Streamlit dashboard run end to end, with tests. Nothing is merged to `main`.

The supplied archive contains 24 seasons although the prompt describes one. The dashboard analyses 2025-26, the most recent complete supplied season. Earlier supplied seasons are used only to train the win-probability model, which is evaluated out of sample on 2025-26.

## Environment

Use Python 3.13 and the project `.venv` selected in `.vscode/settings.json`:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\python.exe -m streamlit run app.py
```

## Structure

- `app.py`: Streamlit entry point
- `src/`: loading, cleaning, validation, reconstruction, metrics, visualization, interface, and pipeline
- `tests/`: calculation and data-quality checks
- `notebooks/`: optional exploration, never the only source of a result
- `docs/`: assignment interpretation, methodology, validation, and development notes
- `data/raw/`: local supplied files, excluded from Git
- `data/processed/`: local reproducible pipeline outputs, excluded from Git

## Data boundaries

Only competition-provided data may be used. No external basketball data, scraping, fabricated results, or unsupported fields. Keep raw data, archives, credentials, local environments, and generated event/player records out of Git. Original inputs must not be changed. Pipeline commands, central metric, assumptions, and validation evidence will be documented on the development branch.
