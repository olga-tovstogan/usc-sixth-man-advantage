"""Read only the supplied, local competition CSVs; never fetch basketball data."""

from pathlib import Path
import re

import pandas as pd


def season_path(season: str, raw_root: Path | str = "data/raw") -> Path:
    if not re.fullmatch(r"20\d{2}-20\d{2}", season):
        raise ValueError("Season must use YYYY-YYYY, for example 2025-2026")
    first, last = map(int, season.split("-"))
    if last != first + 1:
        raise ValueError("Season years must be consecutive")
    matches = sorted(Path(raw_root).rglob(f"{season}_combined_stats.csv"))
    if len(matches) != 1:
        raise FileNotFoundError(f"Expected one supplied CSV for {season}; found {len(matches)} in {raw_root}")
    return matches[0]


def load_events(path: Path | str) -> pd.DataFrame:
    # Preserve identifiers, blanks, and source order. A repeated play_id is not a duplicate event.
    return pd.read_csv(path, dtype=str, keep_default_na=False, on_bad_lines="error", encoding="utf-8-sig")


def load_segments(path: Path | str) -> pd.DataFrame:
    return pd.read_csv(path, dtype={"game_id": str, "segment_id": str})
