"""Rebuild local profiles, validated lineup segments and decision metrics from supplied data."""

import argparse
import json
from pathlib import Path

import pandas as pd

from src.cleaning import clean_events
from src.extract import sha256
from src.loading import load_events, season_path
from src.profile import profile_events, profile_inventory
from src.reconstruction import reconstruct_segments
from src.possessions import add_possessions
from src.validation import validate_events
from src.win_prob import add_segment_context, build_in_season


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False), encoding="utf-8")


def run_pipeline(season="2025-2026", raw_root="data/raw", processed_root="data/processed", inventory=False,
                 allow_incomplete=False):
    source = season_path(season, raw_root)
    output = Path(processed_root) / season
    output.mkdir(parents=True, exist_ok=True)
    # Invalidate the previous success marker before any parsing; stale output must never appear current.
    write_json(output / "run.json", {"season": season, "outputs_complete": False})
    print(f"Loading supplied {season}: {source.name}", flush=True)
    before = sha256(source)
    raw = load_events(source)
    frame = clean_events(raw)
    print(f"Profiling {len(frame):,} rows and validating source-order events...", flush=True)
    profile = profile_events(raw, frame, source)
    del raw
    coverage, validation, quarantine = validate_events(frame, season)
    write_json(output / "profile.json", profile)
    write_json(output / "coverage.json", coverage)
    quarantine.to_csv(output / "quarantine.csv", index=False)
    # allow_incomplete: comparison seasons only; games missing boundaries are quarantined like any other
    if not coverage["internally_complete"] and not allow_incomplete:
        write_json(output / "validation.json", validation)
        raise ValueError("Supplied season failed internal game-boundary coverage; inspect coverage.json before choosing another season")
    accepted = frame.loc[~frame.game_id.isin(set(quarantine.game_id))]
    print(f"Reconstructing {validation['games_accepted']:,} accepted games; quarantining {validation['games_quarantined']:,}...", flush=True)
    if accepted.empty:
        raise ValueError("No games passed validation; dashboard results unavailable")
    segments, audit = reconstruct_segments(accepted)
    grid_path = Path(processed_root) / "win_prob_grid.csv"
    if not grid_path.exists():
        print("Fitting single-season win-probability model (2-fold game cross-fit)...", flush=True)
        build_in_season(source, processed_root, season)
    segments = add_segment_context(segments, pd.read_csv(grid_path))
    segments = add_possessions(segments, accepted)
    segments.to_csv(output / "segments.csv", index=False)
    audit.to_csv(output / "game_audit.csv", index=False)
    validation.update({"zero_duration_segments": int(segments.duration_seconds.eq(0).sum()),
                       "zero_duration_points_for": int(segments.loc[segments.duration_seconds.eq(0), "points_for"].sum()),
                       "accepted_points_conserved": bool(audit.conserved.all()),
                       "accepted_seconds_conserved": bool(audit.conserved.all()),
                       "segments": len(segments), "positive_duration_segments": int(segments.duration_seconds.gt(0).sum()),
                       "source_sha256": before, "source_unchanged": sha256(source) == before,
                       "required_columns_checked": True, "unique_segment_ids": bool(segments.segment_id.is_unique),
                       "metric_duration_policy": "Zero-duration segments retain their original points in segments.csv but are excluded from rates; no points are reassigned."})
    if not validation["source_unchanged"]:
        raise RuntimeError("Source checksum changed during pipeline")
    write_json(output / "validation.json", validation)
    if inventory:
        print("Streaming metadata inventory for every supplied CSV (no multi-season analysis)...", flush=True)
        write_json(output / "archive_inventory.json", profile_inventory(raw_root))
    print("Calculating matched bench metric...", flush=True)
    from src.metrics import score_segments, summarize
    scored = score_segments(segments)
    from src.sub_reasons import tag_substitutions, attach_entry_reason
    subs = tag_substitutions(accepted, pd.read_csv(grid_path))
    subs.to_csv(output / "sub_reasons.csv", index=False)
    scored = attach_entry_reason(scored, subs)
    from src.opponent import player_ratings, add_opponent_strength, adjust_scored
    segments = add_opponent_strength(segments, player_ratings(segments))
    segments.to_csv(output / "segments.csv", index=False)
    scored = adjust_scored(scored, segments)
    from src.replacement import add_replacement, summarize_replacement
    scored = add_replacement(scored, segments)
    summarize_replacement(scored).to_csv(output / "replacement_summary.csv", index=False)
    summarize_replacement(scored, ("team", "player", "entry_reason")).to_csv(
        output / "replacement_by_reason.csv", index=False)
    summarize_replacement(scored, ("team", "player", "replaced")).to_csv(output / "replacement_pairs.csv", index=False)
    from src.clutch import player_bands, clutch_repeatability
    player_bands(scored).to_csv(output / "bands.csv", index=False)
    write_json(output / "clutch_test.json", clutch_repeatability(scored))
    from src.roles import entry_split, lineup_fit
    split, split_test = entry_split(scored)
    split.to_csv(output / "entry_split.csv", index=False)
    fit, fit_test = lineup_fit(scored, segments)
    fit.to_csv(output / "lineup_fit.csv", index=False)
    write_json(output / "role_tests.json", {"entry_split": split_test, "lineup_fit": fit_test})
    from src.validate_extra import run_checks
    write_json(output / "validation_extra.json", run_checks(accepted, segments, subs, pd.read_csv(grid_path)))
    summary = summarize(scored.assign(excess_points=scored.excess_adj))  # opponent-adjusted
    scored.to_csv(output / "scored_segments.csv", index=False)
    summary.to_csv(output / "player_summary.csv", index=False)
    from src.usage import trust_table, shot_map
    trust = trust_table(scored, summary)
    from src.team_profile import team_profile, add_team_relative_trust
    trust = add_team_relative_trust(trust)
    team_profile(segments, scored, trust, subs).to_csv(output / "team_profile.csv", index=False)
    trust.to_csv(output / "trust.csv", index=False)
    shot_map(accepted, segments, set(trust.loc[trust.eligible, "player"])).to_parquet(output / "bench_shots.parquet")
    write_json(output / "run.json", {"season": season, "source_filename": source.name, "source_sha256": before,
                                    "rows": len(frame), "games_accepted": validation["games_accepted"],
                                    "outputs_complete": True})
    print(f"Complete: {len(segments):,} team-perspective segments; outputs in {output}", flush=True)
    return {"profile": profile, "coverage": coverage, "validation": validation, "output": str(output)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--season", default="2025-2026")
    parser.add_argument("--raw-root", default="data/raw")
    parser.add_argument("--processed-root", default="data/processed")
    parser.add_argument("--inventory", action="store_true", help="Also profile widths/row counts of all supplied CSVs")
    parser.add_argument("--allow-incomplete", action="store_true",
                        help="Comparison seasons: quarantine games missing boundaries instead of stopping")
    args = parser.parse_args()
    run_pipeline(args.season, args.raw_root, args.processed_root, args.inventory, args.allow_incomplete)
