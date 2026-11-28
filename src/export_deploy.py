"""Copy the compact results the hosted dashboard needs into deploy/<season>/.

The hosted app cannot see local data/processed or the supplied archive, so this
writes only derived lineup-segment results (gzip CSV, about 5 MB) and the
pipeline's coverage/validation/run reports. No raw play-by-play rows are copied.
Run after `python -m src.pipeline`; commit the deploy/ folder.
"""

import argparse
import gzip
import json
import shutil
from pathlib import Path

REPORTS = ["run.json", "coverage.json", "validation.json", "reliability.json", "quarantine.csv"]


def export(season="2025-2026", processed_root="data/processed", deploy_root="deploy"):
    source, target = Path(processed_root) / season, Path(deploy_root) / season
    run = json.loads((source / "run.json").read_text(encoding="utf-8"))
    if run.get("outputs_complete") is not True:
        raise ValueError("Pipeline run is incomplete; re-run src.pipeline before exporting")
    target.mkdir(parents=True, exist_ok=True)
    with (source / "segments.csv").open("rb") as incoming, \
            gzip.GzipFile(target / "segments.csv.gz", "wb", mtime=0) as outgoing:
        shutil.copyfileobj(incoming, outgoing)
    for name in REPORTS:
        if (source / name).exists():
            shutil.copy2(source / name, target / name)
    grid = Path(processed_root) / "win_prob_eval.json"
    if grid.exists():
        shutil.copy2(grid, target / "win_prob_eval.json")
    print(f"Exported deploy data to {target}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--season", default="2025-2026")
    args = parser.parse_args()
    export(args.season)
