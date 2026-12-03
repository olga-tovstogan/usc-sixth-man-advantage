"""Score-and-clock win-probability model and leverage index.

Observed inputs only: period, remaining_time, home_score, away_score and the final
score of each game in the supplied play-by-play files. The shipped model
(build_in_season, called by src.pipeline) is fit on the 2025-26 season itself; every
reported accuracy number comes from a 2-fold cross-fit split by game, so it is out of
fold. build() is the older multi-season variant, kept only as a robustness check.

Outputs (local, recreated by running this module):
- data/processed/win_prob_grid.csv: P(home win) on a margin x seconds-remaining grid
- data/processed/win_prob_eval.json: hold-out log loss, Brier score and calibration

Limitations (stated, not hidden): possession, timeouts, foul situation and team
strength are not inputs, so the model describes an average matchup state.
"""

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import brier_score_loss, log_loss

REG_SECONDS = 4 * 720
OT_SECONDS = 300
MARGIN_RANGE = np.arange(-40, 41)
SECONDS_GRID = np.arange(0, REG_SECONDS + 1, 6)
COLUMNS = ["game_id", "period", "remaining_time", "home_score", "away_score"]


def clock_seconds(remaining_time):
    """'H:MM:SS' or 'MM:SS' strings to seconds remaining in the period."""
    parts = remaining_time.astype(str).str.split(":", expand=True).astype(float)
    if parts.shape[1] == 3:
        return parts[0] * 3600 + parts[1] * 60 + parts[2]
    return parts[0] * 60 + parts[1]


def game_seconds_remaining(period, period_seconds):
    """Seconds left in regulation; overtime periods use seconds left in that period."""
    period = np.asarray(period)
    regulation = (4 - np.minimum(period, 4)) * 720 + np.asarray(period_seconds)
    return np.where(period <= 4, regulation, np.asarray(period_seconds)).astype(float)


def features(margin, seconds):
    margin, seconds = np.asarray(margin, float), np.asarray(seconds, float)
    return np.column_stack([margin, seconds, margin / np.sqrt(seconds / 60.0 + 1.0)])


def load_states(csv_path):
    """One row per distinct game state with the observed final outcome."""
    df = pd.read_csv(csv_path, usecols=COLUMNS, low_memory=False).dropna()
    df = df.reset_index(drop=True)
    final = df.groupby("game_id").tail(1).set_index("game_id")
    home_win = (final["home_score"] > final["away_score"]).astype(int)
    ties = final["home_score"] == final["away_score"]
    df = df[~df["game_id"].isin(final.index[ties])]
    out = pd.DataFrame({
        "game_id": df["game_id"].to_numpy(),
        "margin": (df["home_score"] - df["away_score"]).to_numpy(),
        "seconds": game_seconds_remaining(df["period"], clock_seconds(df["remaining_time"])),
    })
    out["home_win"] = out["game_id"].map(home_win).to_numpy()
    return out.drop_duplicates()


def fit(states):
    model = HistGradientBoostingClassifier(max_iter=300, learning_rate=0.05,
                                           monotonic_cst=[1, 0, 1], random_state=0)
    model.fit(features(states["margin"], states["seconds"]), states["home_win"])
    return model


def predict(model, margin, seconds):
    return model.predict_proba(features(margin, seconds))[:, 1]


def leverage_from_grid(grid):
    """Leverage index: WP swing of a 2-point possession in this state, mean-normalised.

    Computed as (WP(margin + 3) - WP(margin - 3)) / 3 on the grid, smoothed over a
    centred one-minute clock window because a tree model is piecewise constant, and
    later scaled so the average over observed game states is 1.0. Values above 1 are
    higher-stakes moments.
    """
    wide = grid.pivot(index="seconds", columns="margin", values="wp_home")
    swing = ((wide.shift(-3, axis=1) - wide.shift(3, axis=1)).abs() / 3)
    swing = swing.rolling(11, center=True, min_periods=1).mean()
    swing = swing.bfill(axis=1).ffill(axis=1)
    return swing.stack().rename("swing").reset_index()


def _lookup(grid, home_margin, seconds):
    keys = pd.DataFrame({
        "margin": np.clip(np.asarray(home_margin), MARGIN_RANGE.min(), MARGIN_RANGE.max()).astype(int),
        "seconds": (np.clip(np.asarray(seconds, float), 0, REG_SECONDS) // 6 * 6).astype(int),
    })
    return keys.merge(grid[["margin", "seconds", "wp_home", "leverage"]],
                      on=["margin", "seconds"], how="left", validate="many_to_one")


def add_segment_context(segments, grid):
    """Add leverage and win-probability change to reconstructed team-perspective segments.

    leverage: mean of the leverage index at segment entry and exit (1.0 = average moment).
    wp_start / wpa: the team's win probability at entry and its change over the segment.
    Both use the out-of-sample score-and-clock grid; neither is an observed quantity.
    """
    frame = segments.copy()
    sign = np.where(frame["is_home"].astype(bool), 1, -1)
    start = game_seconds_remaining(frame["period"], frame["start_remaining_seconds"])
    end = game_seconds_remaining(frame["period"], frame["end_remaining_seconds"])
    entry = _lookup(grid, sign * frame["entry_margin"], start)
    exit_ = _lookup(grid, sign * (frame["entry_margin"] + frame["net_points"]), end)
    if entry[["wp_home", "leverage"]].isna().any().any() or exit_[["wp_home", "leverage"]].isna().any().any():
        raise ValueError("Segment state outside the win-probability grid")
    to_team = lambda wp: np.where(sign == 1, wp, 1 - wp)
    frame["leverage"] = (entry["leverage"].to_numpy() + exit_["leverage"].to_numpy()) / 2
    frame["wp_start"] = to_team(entry["wp_home"].to_numpy())
    frame["wpa"] = to_team(exit_["wp_home"].to_numpy()) - frame["wp_start"]
    return frame


def evaluate(model, states):
    p = np.clip(predict(model, states["margin"], states["seconds"]), 1e-6, 1 - 1e-6)
    y = states["home_win"].to_numpy()
    bins = pd.cut(p, np.linspace(0, 1, 11), include_lowest=True)
    calib = pd.DataFrame({"p": p, "y": y}).groupby(bins, observed=True).agg(
        predicted=("p", "mean"), observed=("y", "mean"), n=("y", "size"))
    return {
        "n_states": int(len(y)),
        "log_loss": float(log_loss(y, p)),
        "brier": float(brier_score_loss(y, p)),
        "baseline_brier_constant": float(brier_score_loss(y, np.full_like(p, y.mean()))),
        "calibration": [{"bin": str(k), **{c: float(v) for c, v in row.items()}}
                        for k, row in calib.iterrows()],
    }


def build(raw_dir, out_dir, train_seasons, test_season):
    raw_dir, out_dir = Path(raw_dir), Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    train = pd.concat([load_states(raw_dir / f"{s}_combined_stats.csv") for s in train_seasons])
    test = load_states(raw_dir / f"{test_season}_combined_stats.csv")
    model = fit(train)

    m, s = np.meshgrid(MARGIN_RANGE, SECONDS_GRID)
    grid = pd.DataFrame({"margin": m.ravel(), "seconds": s.ravel()})
    grid["wp_home"] = predict(model, grid["margin"], grid["seconds"])
    lev = leverage_from_grid(grid)
    grid = grid.merge(lev, on=["seconds", "margin"], how="left")
    # normalise leverage by its mean over observed analysis-season states
    clipped = test.assign(margin=test["margin"].clip(-39, 39),
                          seconds=(test["seconds"].clip(0, REG_SECONDS) // 6 * 6).astype(int))
    observed = clipped.merge(grid, on=["margin", "seconds"], how="left")["swing"]
    grid["leverage"] = grid["swing"] / observed.mean()
    grid.drop(columns="swing").to_csv(out_dir / "win_prob_grid.csv", index=False)

    report = {"train_seasons": list(train_seasons), "test_season": test_season,
              "n_train_states": int(len(train)), "holdout": evaluate(model, test)}
    (out_dir / "win_prob_eval.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    h = report["holdout"]
    print(f"Hold-out {test_season}: log loss {h['log_loss']:.4f}, Brier {h['brier']:.4f} "
          f"(constant baseline {h['baseline_brier_constant']:.4f})")
    return grid, report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--raw-dir", type=Path, default=Path("data/raw/data"))
    parser.add_argument("--out-dir", type=Path, default=Path("data/processed"))
    parser.add_argument("--test-season", default="2025-2026")
    parser.add_argument("--train-seasons", nargs="+", default=[
        f"{y}-{y + 1}" for y in range(2015, 2025)])
    args = parser.parse_args()
    build(args.raw_dir, args.out_dir, args.train_seasons, args.test_season)


def build_in_season(csv_path, out_dir, season="2025-2026", seed=0):
    """Single-season variant (case rule: one season only).

    Fits on the analysis season itself. Honesty check: 2-fold cross-fit split by
    game, so every reported calibration number is out-of-fold. The published grid
    comes from a fit on all games of the season.
    """
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    states = load_states(csv_path)
    games = states["game_id"].drop_duplicates().sample(frac=1, random_state=seed)
    fold_a = set(games.iloc[::2])
    in_a = states["game_id"].isin(fold_a)
    oof = pd.concat([states[~in_a].assign(p=predict(fit(states[in_a]), states[~in_a]["margin"], states[~in_a]["seconds"])),
                     states[in_a].assign(p=predict(fit(states[~in_a]), states[in_a]["margin"], states[in_a]["seconds"]))])

    class _Fixed:  # evaluate() takes a model; wrap the out-of-fold predictions
        def predict_proba(self, X):
            return np.column_stack([1 - oof["p"].to_numpy(), oof["p"].to_numpy()])

    model = fit(states)
    m, s = np.meshgrid(MARGIN_RANGE, SECONDS_GRID)
    grid = pd.DataFrame({"margin": m.ravel(), "seconds": s.ravel()})
    grid["wp_home"] = predict(model, grid["margin"], grid["seconds"])
    grid = grid.merge(leverage_from_grid(grid), on=["seconds", "margin"], how="left")
    clipped = states.assign(margin=states["margin"].clip(-39, 39),
                            seconds=(states["seconds"].clip(0, REG_SECONDS) // 6 * 6).astype(int))
    observed = clipped.merge(grid, on=["margin", "seconds"], how="left")["swing"]
    grid["leverage"] = grid["swing"] / observed.mean()
    grid.drop(columns="swing").to_csv(out_dir / "win_prob_grid.csv", index=False)
    report = {"train_seasons": [season], "test_season": season, "method": "2-fold game cross-fit, same season",
              "n_train_states": int(len(states)), "holdout": evaluate(_Fixed(), oof)}
    (out_dir / "win_prob_eval.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    h = report["holdout"]
    print(f"Out-of-fold {season}: log loss {h['log_loss']:.4f}, Brier {h['brier']:.4f} "
          f"(constant baseline {h['baseline_brier_constant']:.4f})")
    return grid, report
