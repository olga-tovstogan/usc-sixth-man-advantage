#!/usr/bin/env bash
# Rebuild every file the dashboard reads (deploy/) from the supplied data zip, then run the tests.
# Usage: bash rebuild.sh path/to/data-20261127T224816Z-1-001.zip      (about 30-40 minutes)
set -euo pipefail
ZIP="${1:?give the path to the supplied data zip}"
PY="${PYTHON:-python}"
rm -f data/processed/win_prob_grid.csv   # force the win-probability model to refit on 2025-26
$PY -m src.extract "$ZIP" --destination data/raw
$PY -m src.pipeline --season 2025-2026
$PY -m src.reliability --season 2025-2026
$PY -m src.export_navya
$PY -m src.navya_checks
$PY -m src.navya_checks2
$PY -m src.decision_value
$PY -m src.game_replay
if [ -f src/scouting.py ]; then $PY -m src.scouting; fi
$PY -m pytest -q
echo "Done. Run: $PY -m streamlit run app.py"
