"""Independently reconcile selected processed results with supplied source events."""

import argparse
import json
import math
from pathlib import Path

import pandas as pd


def close(actual, expected, label):
    if not math.isclose(float(actual), float(expected), abs_tol=1e-7, rel_tol=1e-9):
        raise AssertionError(f"{label}: {actual} != {expected}")


def context(row):
    p, clock, margin = int(row.period), float(row.start_remaining_seconds), float(row.entry_margin)
    phase = f"Q{p}" if p < 4 else ("Q4 early" if clock > 360 else "Q4 late") if p == 4 else "OT"
    band = 0 if margin <= -16 else 1 if margin <= -6 else 2 if margin <= 5 else 3 if margin <= 15 else 4
    starters = 0 if int(row.opponent_starters) <= 2 else 1
    return row.team, row.data_set, phase, band, starters


def audit(season, root=Path(".")):
    folder = root / "data" / "processed" / season
    segments = pd.read_csv(folder / "segments.csv", dtype={"game_id": str})
    scored = pd.read_csv(folder / "scored_segments.csv", dtype={"game_id": str})
    summary = pd.read_csv(folder / "player_summary.csv")
    raw = pd.read_csv(root / "data" / "raw" / "data" / f"{season}_combined_stats.csv",
                      usecols=["game_id", "away_score", "home_score"]
                      + [f"{side}{n}" for side in ("a", "h") for n in range(1, 6)],
                      dtype=str, keep_default_na=False)
    raw["game_id"] = raw["game_id"].str.zfill(10)
    for col in ["away_score", "home_score"]:
        raw[col] = pd.to_numeric(raw[col])
    selected = segments.loc[(segments.points_for + segments.points_against) > 0].head(8)
    extra = segments.loc[(segments.duration_seconds == 0) & ((segments.points_for + segments.points_against) > 0)].head(4)
    selected = pd.concat([selected, extra]).drop_duplicates("segment_id")
    checked = []
    for row in selected.itertuples():
        first, last = int(row.source_start_row) - 2, int(row.source_end_row) - 2
        events = raw.iloc[first:last + 1]
        assert not events.empty and events.game_id.eq(row.game_id).all()
        prior = raw.iloc[first - 1] if first > 0 and raw.iloc[first - 1].game_id == row.game_id else None
        home_before, away_before = (int(prior.home_score), int(prior.away_score)) if prior is not None else (0, 0)
        dh = int(events.iloc[-1].home_score) - home_before
        da = int(events.iloc[-1].away_score) - away_before
        pf, pa = (dh, da) if row.is_home else (da, dh)
        close(row.points_for, pf, "source points for")
        close(row.points_against, pa, "source points against")
        close(row.net_points, pf - pa, "source net points")
        close(row.entry_margin, home_before - away_before if row.is_home else away_before - home_before, "entry margin")
        own = "h" if row.is_home else "a"
        expected = set(json.loads(row.lineup))
        previous_h, previous_a = home_before, away_before
        scored_rows = []
        for event in events.itertuples():
            if event.home_score != previous_h or event.away_score != previous_a:
                assert {getattr(event, f"{own}{n}") for n in range(1, 6)} == expected
                scored_rows.append(int(event.Index) + 2)
            previous_h, previous_a = event.home_score, event.away_score
        checked.append({"segment_id": row.segment_id, "source_start_row": row.source_start_row,
                        "source_end_row": row.source_end_row, "points_for": pf, "points_against": pa,
                        "scoring_source_rows": scored_rows})

    positive = segments.loc[segments.duration_seconds > 0].copy()
    positive["audit_context"] = [context(x) for x in positive.itertuples()]
    positive["audit_lineup"] = positive.lineup.map(lambda x: set(json.loads(x)))
    matched = scored.loc[scored.matched.eq(True)].head(5)
    assert len(matched) > 0, "No matched exposures available for metric audit"
    benchmarks = []
    for row in matched.itertuples():
        key = context(row)
        peers = positive.loc[
            positive.audit_context.map(lambda x: x == key)
            & positive.game_id.ne(row.game_id)
            & positive.audit_lineup.map(lambda lineup: row.player not in lineup)
        ]
        minutes = peers.duration_seconds.sum() / 60
        games = peers.game_id.nunique()
        assert minutes >= 10 - 1e-9 and games >= 3
        rate = peers.net_points.sum() / minutes
        close(row.baseline_minutes, minutes, "off-court other-game baseline minutes")
        close(row.baseline_games, games, "off-court other-game baseline games")
        close(row.baseline_rate, rate, "baseline rate")
        close(row.excess_points, row.net_points - rate * row.duration_seconds / 60, "excess points")
        benchmarks.append({"segment_id": row.segment_id, "player": row.player,
                           "baseline_minutes": minutes, "baseline_games": int(games), "baseline_rate": rate})

    candidate = summary.loc[summary.eligible.eq(True)].iloc[0]
    exposures = scored.loc[scored.team.eq(candidate.team) & scored.player.eq(candidate.player) & scored.matched.eq(True)]
    minutes = exposures.duration_seconds.sum() / 60
    excess = (exposures.net_points - exposures.baseline_rate * exposures.duration_seconds / 60).sum()
    close(candidate.lift, 12 * excess / (minutes + candidate.prior_minutes), "displayed shrunk lift")
    close(candidate.raw_lift, 12 * excess / minutes, "unshrunk lift")
    report = {"season": season, "passed": True, "source_segments_checked": len(checked),
              "benchmarks_checked": len(benchmarks), "event_checks": checked,
              "benchmark_checks": benchmarks,
              "summary_check": {"team": candidate.team, "player": candidate.player,
                                "matched_minutes": minutes, "excess_points": excess,
                                "prior_minutes": float(candidate.prior_minutes), "lift": float(candidate.lift)}}
    (folder / "audit.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({key: report[key] for key in ["season", "passed", "source_segments_checked", "benchmarks_checked"]}))
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--season", default="2025-2026")
    audit(parser.parse_args().season)
