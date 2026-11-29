"""Split-season reliability of the bench lift: does a reserve's score repeat?

Each team-reserve pair's matched exposure is split in two by game, then the
lift is recomputed on each half using the same full-season benchmarks. The
correlation across reserves between halves measures how much of the score is a
repeatable signal rather than noise. Two splits are reported:

- alternating: odd vs even games in date order (balances schedule and roster changes)
- chronological: first vs second half of the reserve's matched games (a harder,
  forward-looking test: early-season lift predicting later-season lift)

Output: data/processed/<season>/reliability.json
"""

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from src.metrics import summarize


def split_halves(scored, how="alternating"):
    """Label each matched exposure 0/1 by the reserve's own game order."""
    matched = scored.loc[scored["matched"]].copy()
    games = (matched[["team", "player", "game_id", "date"]].drop_duplicates()
             .sort_values(["team", "player", "date", "game_id"]))
    games["order"] = games.groupby(["team", "player"]).cumcount()
    games["count"] = games.groupby(["team", "player"])["game_id"].transform("size")
    if how == "alternating":
        games["half"] = games["order"] % 2
    elif how == "chronological":
        games["half"] = (games["order"] >= games["count"] / 2).astype(int)
    else:
        raise ValueError("how must be 'alternating' or 'chronological'")
    return matched.merge(games[["team", "player", "game_id", "half"]],
                         on=["team", "player", "game_id"], validate="many_to_one")


def split_half_reliability(scored, how="alternating", measure="lift", prior_minutes=60.0,
                           min_minutes_each=60.0):
    halves = split_halves(scored, how)
    parts = []
    for half, group in halves.groupby("half"):
        summary = summarize(group.drop(columns="half"), prior_minutes=prior_minutes,
                            min_minutes=0, min_games=1, bootstrap_repetitions=0)
        parts.append(summary[["team", "player", measure, "matched_minutes"]]
                     .rename(columns={measure: f"value_{half}", "matched_minutes": f"minutes_{half}"}))
    both = parts[0].merge(parts[1], on=["team", "player"])
    both = both.loc[(both["minutes_0"] >= min_minutes_each) & (both["minutes_1"] >= min_minutes_each)]
    both = both.dropna(subset=["value_0", "value_1"])
    r = float(np.corrcoef(both["value_0"], both["value_1"])[0, 1]) if len(both) > 2 else float("nan")
    spearman = float(both["value_0"].rank().corr(both["value_1"].rank())) if len(both) > 2 else float("nan")
    full = 2 * r / (1 + r) if np.isfinite(r) and r > -1 else float("nan")
    sign_agree = float((np.sign(both["value_0"]) == np.sign(both["value_1"])).mean()) if len(both) else float("nan")
    return {"split": how, "measure": measure, "reserves": int(len(both)),
            "min_minutes_each_half": min_minutes_each, "pearson_r": r, "spearman_rho": spearman,
            "spearman_brown_full_season": full, "sign_agreement": sign_agree}


def prior_check(scored, priors=(0, 30, 60, 120, 240, 480, 960, 1920), min_minutes_each=30.0):
    """Which neutral prior best predicts later-season lift from early-season exposure?

    Early half (chronological) lift with prior lambda predicts the later half's
    unshrunk lift; error is weighted by later-half matched minutes. The value
    with the lowest error is the empirically best shrinkage for this season.
    """
    halves = split_halves(scored, "chronological")
    late = summarize(halves.loc[halves["half"] == 1].drop(columns="half"), prior_minutes=0,
                     min_minutes=0, min_games=1, bootstrap_repetitions=0)
    late = late[["team", "player", "raw_lift", "matched_minutes"]].rename(
        columns={"raw_lift": "late", "matched_minutes": "late_minutes"})
    early = halves.loc[halves["half"] == 0].drop(columns="half")
    rows = []
    for prior in priors:
        summary = summarize(early, prior_minutes=float(prior), min_minutes=0, min_games=1,
                            bootstrap_repetitions=0)
        joined = summary[["team", "player", "lift", "matched_minutes"]].merge(late, on=["team", "player"])
        joined = joined.loc[(joined["matched_minutes"] >= min_minutes_each)
                            & (joined["late_minutes"] >= min_minutes_each)].dropna()
        error = float(np.average((joined["lift"] - joined["late"]) ** 2, weights=joined["late_minutes"]))
        rows.append({"prior_minutes": prior, "reserves": int(len(joined)), "weighted_mse": error})
    best = min(rows, key=lambda row: row["weighted_mse"])
    return {"priors": rows, "best_prior_minutes": best["prior_minutes"]}


def run(season, processed_root="data/processed"):
    folder = Path(processed_root) / season
    scored = pd.read_csv(folder / "scored_segments.csv", dtype={"game_id": str, "segment_id": str})
    scored["matched"] = scored["matched"].astype(str).str.lower().eq("true")
    results = [split_half_reliability(scored, how, measure)
               for how in ("alternating", "chronological") for measure in ("lift", "leverage_lift")]
    if "excess_adj" in scored:
        scored = scored.assign(excess_points=scored["excess_adj"])  # opponent-adjusted (item 5)
        results += [split_half_reliability(scored, "alternating", "lift", 480.0) | {"note": "opponent-adjusted"}]
    shrinkage = prior_check(scored)
    hl = scored.loc[scored["leverage"] >= 1.5]
    high_leverage = {"split_half": split_half_reliability(hl, "alternating", "lift", 120.0, 20.0),
                     "shrinkage": prior_check(hl, min_minutes_each=20.0)}
    (folder / "reliability.json").write_text(
        json.dumps({"split_half": results, "shrinkage": shrinkage, "high_leverage": high_leverage}, indent=2),
        encoding="utf-8")
    for row in shrinkage["priors"]:
        print(f"prior {row['prior_minutes']:>4} min: weighted MSE {row['weighted_mse']:.2f} (n={row['reserves']})")
    for row in results:
        print(f"{row['split']:>13} {row['measure']:>13}: n={row['reserves']}, r={row['pearson_r']:.3f}, "
              f"rho={row['spearman_rho']:.3f}, sign agreement={row['sign_agreement']:.0%}")
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--season", default="2025-2026")
    parser.add_argument("--processed-root", default="data/processed")
    args = parser.parse_args()
    run(args.season, args.processed_root)
