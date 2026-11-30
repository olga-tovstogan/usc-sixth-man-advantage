"""Sharpen the Bench Trust Gap: decision value in wins, and pace.

Two checks on the one headline metric (leverage-weighted, opponent-adjusted lift):

1. Decision backtest in wins. Label reserves on the first half of the regular
   season (as in src.navya_checks), then replay the second half: if each team had
   moved its "rethink" reserves' close-game minutes to its own "play more"
   reserves, never more than doubling what those receivers actually played, how
   many points and wins would the observed second-half gap have been worth?
   The gap and its 90% range come from a game-cluster bootstrap on second-half
   close-game minutes, which the labels never saw.

2. Pace. The headline is per 12 minutes. Here the same metric is computed per 100
   estimated possessions, and the trust-gap finding is re-checked separately in
   fast- and slow-paced games (split at the median game pace).

Writes deploy/<season>/navya/decision_value.json and win_prob_grid.csv.gz (for the
win-probability card). Supplied 2025-26 data only.
"""

import json
from pathlib import Path

import numpy as np
import pandas as pd

from src.navya_checks import (BOOT, HALF_GAMES, HALF_MIN, MIN_GAMES, MIN_MIN, PRIOR, per_player,
                              quadrants, rate)
from src.usage import HIGH_LEVERAGE

COLUMNS = ["team", "player", "game_id", "date", "data_set", "minutes", "matched", "excess_adj",
           "leverage", "possessions"]


def load(season="2025-2026", processed_root="data/processed", deploy_root="deploy"):
    src, dst = Path(processed_root) / season, Path(deploy_root) / season / "navya"
    s = pd.read_csv(src / "scored_segments.csv", dtype={"game_id": str}, usecols=COLUMNS)
    s = s[s.matched & (s.minutes > 0)]
    roles = pd.read_csv(dst / "roles.csv")
    return s.merge(roles[roles.bench_game_share >= 0.5][["team", "player"]], on=["team", "player"])


def movable_minutes(h2_close, labels):
    """Per team: close-game minutes that could move from 'rethink' to 'play more'.

    Capped at the receivers' own second-half close-game minutes (at most doubling them),
    so the replay never asks a reserve to play far beyond what he actually played.
    """
    tagged = h2_close.merge(labels[["team", "player", "quadrant"]], on=["team", "player"])
    by = tagged.groupby(["team", "quadrant"]).minutes.sum().unstack(fill_value=0.0)
    for q in ("rethink", "play_more"):
        if q not in by:
            by[q] = 0.0
    out = pd.DataFrame({"rethink_minutes": by["rethink"], "play_more_minutes": by["play_more"]})
    out["movable_minutes"] = np.minimum(out.rethink_minutes, out.play_more_minutes)
    return out.reset_index()


def group_gap_draws(pm, rt, seed=11, boot=BOOT):
    """Bootstrap draws (game clusters) of rate(play more) - rate(rethink), prior 0."""
    rng = np.random.default_rng(seed)
    ga, gb = dict(tuple(pm.groupby("game_id"))), dict(tuple(rt.groupby("game_id")))
    games = np.array(sorted(set(ga) | set(gb)))
    draws = []
    for _ in range(boot):
        pick = rng.choice(games, len(games))
        a = [ga[g] for g in pick if g in ga]
        b = [gb[g] for g in pick if g in gb]
        if a and b:
            draws.append(rate(pd.concat(a), 0) - rate(pd.concat(b), 0))
    return np.array(draws)


def to_wins(points, close_leverage, wins_per_point):
    """Close-game points -> wins: weight by the stakes of those minutes, then points -> wins."""
    return points * close_leverage * wins_per_point


def decision_backtest(s, close_leverage, wins_per_point):
    reg = s[~s.data_set.str.contains("Playoffs|Play-In")]
    mid = pd.to_datetime(reg.drop_duplicates("game_id").date).median()
    h1 = reg[pd.to_datetime(reg.date) <= mid]
    h2 = reg[pd.to_datetime(reg.date) > mid]
    labels = quadrants(per_player(h1, HALF_MIN, HALF_GAMES))
    h2_close = h2[h2.leverage >= HIGH_LEVERAGE]
    groups = {q: h2_close.merge(labels[labels.quadrant == q][["team", "player"]], on=["team", "player"])
              for q in ("play_more", "rethink")}
    gap = rate(groups["play_more"], 0) - rate(groups["rethink"], 0)
    draws = group_gap_draws(groups["play_more"], groups["rethink"])
    lo, hi = np.percentile(draws, [5, 95])
    teams = movable_minutes(h2_close, labels)
    moved = float(teams.movable_minutes.sum())
    all_rethink = float(teams.rethink_minutes.sum())
    points = moved * gap / 12
    wins = to_wins(points, close_leverage, wins_per_point)
    per_team = teams.assign(points=teams.movable_minutes * gap / 12)
    per_team["wins"] = to_wins(per_team.points, close_leverage, wins_per_point)
    return {
        "split_date": str(mid.date()),
        "second_half_games": int(h2.game_id.nunique()),
        "gap_per_12": float(gap), "gap_lo": float(lo), "gap_hi": float(hi),
        "rethink_close_minutes": all_rethink, "movable_close_minutes": moved,
        "teams_with_a_move": int((teams.movable_minutes > 0).sum()),
        "points": float(points), "points_lo": float(moved * lo / 12), "points_hi": float(moved * hi / 12),
        "wins": float(wins),
        "wins_lo": float(to_wins(moved * lo / 12, close_leverage, wins_per_point)),
        "wins_hi": float(to_wins(moved * hi / 12, close_leverage, wins_per_point)),
        "wins_if_all_rethink_minutes_moved": float(to_wins(all_rethink * gap / 12, close_leverage,
                                                           wins_per_point)),
        "close_leverage": close_leverage, "wins_per_point": wins_per_point,
        "top_teams": per_team.sort_values("wins", ascending=False).head(5)[
            ["team", "movable_minutes", "wins"]].to_dict("records"),
    }


def per_possession(df, prior_poss):
    d = df.assign(lp=df.leverage * df.possessions, lex=df.leverage * df.excess_adj,
                  hl_min=df.minutes.where(df.leverage >= HIGH_LEVERAGE, 0.0))
    g = d.groupby(["team", "player"]).agg(minutes=("minutes", "sum"), lp=("lp", "sum"), lex=("lex", "sum"),
                                         hl_min=("hl_min", "sum"), games=("game_id", "nunique")).reset_index()
    g["impact_100"] = 100 * g.lex / (g.lp + prior_poss)
    g["trust"] = g.hl_min / g.minutes
    return g[(g.minutes >= MIN_MIN) & (g.games >= MIN_GAMES)]


def pace_check(s):
    poss_per_min = float(s.possessions.sum() / s.minutes.sum())
    prior_poss = PRIOR * poss_per_min  # same 480-minute prior, in possessions
    per12 = quadrants(per_player(s, MIN_MIN, MIN_GAMES))
    per100 = per_possession(s, prior_poss)
    both = per12.merge(per100[["team", "player", "impact_100"]], on=["team", "player"])
    same_side = float((np.sign(both.impact) == np.sign(both.impact_100)).mean())

    game = s.groupby("game_id").agg(poss=("possessions", "sum"), minutes=("minutes", "sum"))
    pace = 48 * game.poss / game.minutes  # possessions per 48 minutes of these bench stretches
    cut = float(pace.median())
    fast_games = set(pace.index[pace > cut])
    split = {}
    for name, part in (("fast", s[s.game_id.isin(fast_games)]), ("slow", s[~s.game_id.isin(fast_games)])):
        g = per_player(part, MIN_MIN / 2, MIN_GAMES - 2)
        split[name] = {"reserves": int(len(g)), "trust_vs_impact_r": float(g.trust.corr(g.impact)),
                       "mean_pace": float(pace[pace.index.isin(set(part.game_id))].mean())}
    fast = per_player(s[s.game_id.isin(fast_games)], MIN_MIN / 2, MIN_GAMES - 2)
    slow = per_player(s[~s.game_id.isin(fast_games)], MIN_MIN / 2, MIN_GAMES - 2)
    fs = fast.merge(slow, on=["team", "player"], suffixes=("_fast", "_slow"))
    return {
        "possessions_per_minute": poss_per_min, "prior_possessions": prior_poss,
        "reserves": int(len(both)),
        "rank_corr_per12_vs_per100": float(both.impact.rank().corr(both.impact_100.rank())),
        "same_help_or_hurt_share": same_side,
        "trust_vs_impact_r_per12": float(both.trust.corr(both.impact)),
        "trust_vs_impact_r_per100": float(both.trust.corr(both.impact_100)),
        "median_game_pace": cut, "split": split,
        "fast_vs_slow_impact_r": float(fs.impact_fast.corr(fs.impact_slow)), "fast_slow_reserves": int(len(fs)),
    }


def run(season="2025-2026", processed_root="data/processed", deploy_root="deploy"):
    dst = Path(deploy_root) / season / "navya"
    checks = json.loads((dst / "checks.json").read_text())
    s = load(season, processed_root, deploy_root)
    out = {"decision_backtest": decision_backtest(s, checks["close_leverage"], checks["wins_per_point"]),
           "pace": pace_check(s)}
    (dst / "decision_value.json").write_text(json.dumps(out, indent=2))
    export_grid(processed_root, deploy_root, season)
    return out



# ---------------------------------------------------------------- win-probability card
STINT_MINUTES = 4.3  # median bench stint length in 2025-26 (src.navya_checks2 fatigue check)


def export_grid(processed_root="data/processed", deploy_root="deploy", season="2025-2026"):
    """Compact copy of the single-season win-probability grid for the hosted page."""
    grid = pd.read_csv(Path(processed_root) / "win_prob_grid.csv")
    out = Path(deploy_root) / season / "navya" / "win_prob_grid.csv.gz"
    grid.round(5).to_csv(out, index=False, compression={"method": "gzip", "mtime": 0})
    return out


def team_wp(grid, margin, seconds_left):
    """Win probability for a team leading by `margin`, home and away averaged (no venue input)."""
    g = grid.set_index(["margin", "seconds"])["wp_home"]
    lo, hi = int(grid.margin.min()), int(grid.margin.max())
    sec = int(min(max(seconds_left, 0), grid.seconds.max()) // 6 * 6)
    m = int(min(max(margin, lo), hi))
    return float((g[(m, sec)] + 1 - g[(-m, sec)]) / 2)


def wp_gain(grid, margin, seconds_left, gap_per_12, window_minutes=STINT_MINUTES):
    """Win-probability change from playing a reserve whose lift is `gap_per_12` higher.

    Expected extra points over the window = gap x window / 12 (window capped by the time
    left). They are valued with the local slope of win probability in score margin at
    this moment: (WP(m + 1) - WP(m - 1)) / 2. Linear in a few points, which is the size
    of a bench-stint gap. Returns (wp_now, wp_change, expected_points).
    """
    minutes = min(window_minutes, max(seconds_left, 0) / 60)
    points = gap_per_12 * minutes / 12
    slope = (team_wp(grid, margin + 1, seconds_left) - team_wp(grid, margin - 1, seconds_left)) / 2
    return team_wp(grid, margin, seconds_left), points * slope, points


def moment_bands(minutes_left, margin):
    """Map an exact game state to the metric's context bands (src.metrics)."""
    if minutes_left <= 6:
        phase = ["Q4 late"]
    elif minutes_left <= 12:
        phase = ["Q4 early"]
    elif minutes_left <= 24:
        phase = ["Q3"]
    else:
        phase = ["Q1", "Q2"]
    if margin <= -16:
        band = "Trailing 16+"
    elif margin <= -6:
        band = "Trailing 6–15"
    elif margin <= 5:
        band = "Within 5"
    elif margin <= 15:
        band = "Leading 6–15"
    else:
        band = "Leading 16+"
    return phase, band


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
