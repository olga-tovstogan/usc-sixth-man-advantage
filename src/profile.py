"""Reproducible metadata profiling, keeping restricted event rows local."""

import csv
from pathlib import Path
import pandas as pd


def profile_events(raw, cleaned, source):
    columns = []
    for name in raw.columns:
        values = raw[name]
        present = values.loc[values.str.strip().ne("")]
        numeric = pd.to_numeric(present, errors="coerce")
        if name in {"game_id", "play_id"}:
            inferred = "identifier string (do not coerce game_id)"
        elif len(present) and numeric.notna().all():
            inferred = "integer" if (numeric % 1 == 0).all() else "number"
        else:
            inferred = "text" if len(present) else "empty"
        columns.append({"name": name, "source_dtype": str(values.dtype), "inferred_type": inferred,
                        "missing": int(values.str.strip().eq("").sum()),
                        "distinct_nonmissing": int(present.nunique())})
    return {"source_filename": Path(source).name, "rows": len(raw), "columns": len(raw.columns),
            "fields": columns, "exact_duplicate_records": int(raw.duplicated().sum()),
            "repeated_game_play_keys": int(cleaned.duplicated(["game_id", "play_id"]).sum()),
            "event_types": {str(k): int(v) for k, v in raw["event_type"].value_counts().items()},
            "game_id_source_lengths": {str(k): int(v) for k, v in raw.game_id.str.len().value_counts().items()},
            "ordering": "Original CSV logical record order; source_row breaks repeated play_id ties.",
            "player_identity": "Lineup/substitution names; player field can contain numeric_id/name. Team+name is analysis key, not a guaranteed global player ID.",
            "possession_warning": "possession is a jump-ball recipient, not a possession counter; team_possession is not a validated possession sequence."}


def profile_inventory(raw_root):
    """Optional streaming width/row inventory for every supplied season, including malformed legacy rows."""
    result = []
    for path in sorted(Path(raw_root).rglob("*_combined_stats.csv")):
        with path.open(encoding="utf-8-sig", newline="") as stream:
            reader = csv.reader(stream)
            names = next(reader)
            rows, bad = 0, 0
            for row in reader:
                rows += 1
                bad += len(row) != len(names)
        result.append({"filename": path.name, "bytes": path.stat().st_size,
                       "rows": rows, "columns": len(names), "malformed_width_records": bad})
    return result
