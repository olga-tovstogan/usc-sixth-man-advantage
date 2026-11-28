# USC Sixth Man Advantage

Development project for the November 2026 USC Sports Data Analytics Case Competition. The objective is one coach-ready decision tool for evaluating substitute players using only the supplied play-by-play data.

## Status

Initial project foundation. Analytical and dashboard development takes place on `olga-dashboard` after this foundation is committed to `main`. This repository is private; nothing has been deployed, merged, or submitted. No collaborators are added.

The supplied archive contains multiple seasons although the prompt describes one season. The dashboard will use the most recent complete supplied season after coverage validation. The original PDF and ZIP remain unchanged in Downloads.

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
