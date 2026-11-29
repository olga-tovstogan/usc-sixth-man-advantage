"""Compact inputs for the trust-vs-impact page (pages/1_Bench_trust.py).

exposures.csv.gz: matched bench exposures summed per
  team x player x game x unit x competition x back-to-back x entry reason x high-leverage flag
so the page can recompute the leverage-weighted lift under any filter without
the 130 MB scored table.
moments.parquet: matched bench exposure summed per team x player x game x situation band,
for the per-moment ranking. No raw play-by-play rows are exported.
"""

import json
import shutil
from pathlib import Path

import numpy as np
import pandas as pd

from src.usage import HIGH_LEVERAGE


def export(season="2025-2026", processed_root="data/processed", deploy_root="deploy"):
    src, dst = Path(processed_root) / season, Path(deploy_root) / season / "navya"
    dst.mkdir(parents=True, exist_ok=True)
    s = pd.read_csv(src / "scored_segments.csv", dtype={"game_id": str},
                    usecols=["team", "player", "game_id", "date", "data_set", "bench_players", "matched",
                             "minutes", "excess_adj", "leverage", "entry_reason"])
    s = s[s.matched]
    nb = s.bench_players.str.count('"') // 2
    s["unit"] = pd.cut(nb, [0, 1, 2, 4, 5], labels=["1 reserve", "2 reserves", "3-4 reserves", "All-bench"]).astype(str)
    s["competition"] = s.data_set.str.extract(r"(Regular Season|In-Season Tournament|Playoffs|Play-In)")[0] \
        .replace({"In-Season Tournament": "Regular Season", "Play-In": "Playoffs"})
    days = pd.to_datetime(s[["team", "game_id", "date"]].drop_duplicates().sort_values("date").assign(
        d=lambda x: pd.to_datetime(x.date)).set_index(["team", "game_id"]).d)
    gap = days.groupby(level="team").diff().dt.days
    s["b2b"] = pd.MultiIndex.from_frame(s[["team", "game_id"]]).map(gap.eq(1).to_dict()).fillna(False).astype(bool)
    s["hl"] = s.leverage >= HIGH_LEVERAGE
    s["entry_reason"] = s.entry_reason.fillna("unknown")
    s = s.assign(lm=s.leverage * s.minutes, le=s.leverage * s.excess_adj)
    keys = ["team", "player", "game_id", "unit", "competition", "b2b", "entry_reason", "hl"]
    g = s.groupby(keys)[["minutes", "excess_adj", "lm", "le"]].sum().round(4).reset_index()
    g.to_csv(dst / "exposures.csv.gz", index=False, compression={"method": "gzip", "mtime": 0})
    for name in ["trust.csv", "team_profile.csv", "bands.csv", "clutch_test.json", "role_tests.json",
                 "validation_extra.json", "reliability.json", "validation.json"]:
        if (src / name).exists():
            shutil.copy2(src / name, dst / name)
    if (Path(processed_root) / "win_prob_eval.json").exists():  # season-level win-probability accuracy
        shutil.copy2(Path(processed_root) / "win_prob_eval.json", dst / "win_prob_eval.json")
    # how often each player came off the bench (starters returning from rest are not reserves)
    seg = pd.read_csv(src / "segments.csv", usecols=["team", "game_id", "lineup", "bench_players"], dtype={"game_id": str})
    played = seg.assign(p=seg.lineup.map(json.loads)).explode("p").drop_duplicates(["team", "game_id", "p"])
    bench = seg.assign(p=seg.bench_players.map(json.loads)).explode("p").dropna().drop_duplicates(["team", "game_id", "p"])
    role = pd.DataFrame({"games": played.groupby(["team", "p"]).size(), "bench_games": bench.groupby(["team", "p"]).size()})
    role = role.fillna(0).rename_axis(["team", "player"]).reset_index()
    role["bench_game_share"] = role.bench_games / role.games
    role.to_csv(dst / "roles.csv", index=False)
    shots = pd.read_parquet(src / "bench_shots.parquet")
    shots[["team", "reserve", "x_ft", "y_ft", "made", "type", "area_detail", "leverage"]].dropna() \
        .astype({"x_ft": "float32", "y_ft": "float32", "leverage": "float32"}).to_parquet(dst / "shots.parquet")
    # Per-moment inputs for the "During the Game" ranking, aggregated to team x player x game x situation
    # (no segment rows). leverage is the minutes-weighted mean and excess_adj is scaled so that
    # leverage * excess_adj equals the summed leverage-weighted excess, which keeps the stakes-weighted
    # lift and its game-bootstrap range from src.metrics.summarize exact.
    mom = pd.read_csv(src / "scored_segments.csv", dtype={"game_id": str},
                      usecols=["team", "player", "game_id", "minutes", "matched", "excess_adj",
                               "baseline_games", "leverage", "phase", "margin_band", "opponent_starter_band",
                               "entry_margin"])
    mom = mom[mom.matched & (mom.minutes > 0)]
    mom["lead"] = np.select([mom.entry_margin > 0, mom.entry_margin < 0], ["ahead", "behind"], "tied")
    mom = mom.assign(lm=mom.leverage * mom.minutes, lex=mom.leverage * mom.excess_adj)
    keys = ["team", "player", "game_id", "phase", "margin_band", "opponent_starter_band", "lead"]
    mom = mom.groupby(keys).agg(minutes=("minutes", "sum"), lm=("lm", "sum"), lex=("lex", "sum"),
                                baseline_games=("baseline_games", "min")).reset_index()
    mom["leverage"] = mom.lm / mom.minutes
    mom["excess_adj"] = (mom.lex / mom.leverage.where(mom.leverage > 0)).fillna(0.0)  # zero-stakes minutes carry no weight
    mom[keys + ["minutes", "leverage", "excess_adj", "baseline_games"]].round(5) \
        .to_parquet(dst / "moments.parquet", index=False)
    # "Why this player": points scored and allowed per quarter with the reserve on court, against the
    # team's other reserves (all bench minutes, not context-matched; descriptive only).
    seg = pd.read_csv(src / "scored_segments.csv", dtype={"game_id": str},
                      usecols=["team", "player", "minutes", "points_for", "points_against", "matched", "leverage",
                               "excess_adj", "lineup"])
    seg = seg[seg.minutes > 0]
    st_ = seg.groupby(["team", "player"])[["minutes", "points_for", "points_against"]].sum().reset_index()
    tot = st_.groupby("team")[["minutes", "points_for", "points_against"]].transform("sum")
    st_["for_q"] = 12 * st_.points_for / st_.minutes
    st_["against_q"] = 12 * st_.points_against / st_.minutes
    st_["team_for_q"] = 12 * (tot.points_for - st_.points_for) / (tot.minutes - st_.minutes)
    st_["team_against_q"] = 12 * (tot.points_against - st_.points_against) / (tot.minutes - st_.minutes)
    st_.round(4).to_csv(dst / "style.csv", index=False)
    # "Who to pair them with": the headline metric for each reserve x teammate on court together (matched minutes).
    m = seg[seg.matched].assign(mate=seg.lineup.map(json.loads)).explode("mate")
    m = m[m.mate != m.player]
    m = m.assign(lm=m.leverage * m.minutes, lex=m.leverage * m.excess_adj)
    pairs = m.groupby(["team", "player", "mate"]).agg(minutes=("minutes", "sum"), lm=("lm", "sum"),
                                                      lex=("lex", "sum")).reset_index()
    pairs[pairs.minutes >= 30].round(4).to_csv(dst / "pairs.csv.gz", index=False,
                                               compression={"method": "gzip", "mtime": 0})
    print(f"Exported {len(g):,} exposure rows to {dst}")


if __name__ == "__main__":
    export()
