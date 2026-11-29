"""Checks that qualify the bench-trust advice, all on the one headline metric.

Headline metric: leverage-weighted, opponent-adjusted context lift per 12 minutes,
12 * sum(leverage * excess_adj) / (sum(leverage * minutes) + prior).

1. Minutes load: do reserves keep helping in games where they play more than usual?
2. Backtest: classify reserves on the first half of the regular season, then check
   the second half. Does the metric beat the coaches' own trust at predicting
   second-half impact, and did close-game minutes given to first-half "play more"
   reserves go better than minutes given to "rethink" reserves?
3. Wins per point: season point differential -> wins, fitted on the 30 teams, used to
   turn points into expected wins for the "wins left on the bench" estimate.

Writes deploy/<season>/navya/checks.json. Only supplied 2025-26 play-by-play is used.
"""

import json
from pathlib import Path

import numpy as np
import pandas as pd

from src.usage import HIGH_LEVERAGE

PRIOR, MIN_MIN, MIN_GAMES = 480.0, 30.0, 5
HALF_MIN, HALF_GAMES = 20.0, 4
BOOT = 500


def rate(df, prior=PRIOR):
    lm = (df.leverage * df.minutes).sum()
    return 12 * (df.leverage * df.excess_adj).sum() / (lm + prior) if lm + prior > 0 else np.nan


def per_player(df, min_min, min_games, prior=PRIOR):
    d = df.assign(lm=df.leverage * df.minutes, lex=df.leverage * df.excess_adj,
                  hl_min=df.minutes.where(df.leverage >= HIGH_LEVERAGE, 0.0))
    g = d.groupby(["team", "player"]).agg(minutes=("minutes", "sum"), lm=("lm", "sum"), lex=("lex", "sum"),
                                         hl_min=("hl_min", "sum"), games=("game_id", "nunique")).reset_index()
    g["impact"] = 12 * g.lex / (g.lm + prior)
    g["trust"] = g.hl_min / g.minutes
    return g[(g.minutes >= min_min) & (g.games >= min_games)].copy()


def quadrants(g):
    cut = g.trust.median()
    good, trusted = g.impact > 0, g.trust >= cut
    g["quadrant"] = np.select([good & trusted, good & ~trusted, ~good & trusted],
                              ["keep", "play_more", "rethink"], "fine")
    return g


def boot_diff(a, b, seed=7):
    """Game-cluster bootstrap of rate(a) - rate(b) (prior 0), 90% range."""
    rng = np.random.default_rng(seed)
    ga = {k: v for k, v in a.groupby("game_id")}
    gb = {k: v for k, v in b.groupby("game_id")}
    games = np.array(sorted(set(ga) | set(gb)))
    est = []
    for _ in range(BOOT):
        pick = rng.choice(games, len(games))
        sa = pd.concat([ga[x] for x in pick if x in ga]) if any(x in ga for x in pick) else a.iloc[:0]
        sb = pd.concat([gb[x] for x in pick if x in gb]) if any(x in gb for x in pick) else b.iloc[:0]
        est.append(rate(sa, 0) - rate(sb, 0))
    return float(np.nanpercentile(est, 5)), float(np.nanpercentile(est, 95))


def run(season="2025-2026", processed_root="data/processed", deploy_root="deploy"):
    src, dst = Path(processed_root) / season, Path(deploy_root) / season / "navya"
    s = pd.read_csv(src / "scored_segments.csv", dtype={"game_id": str},
                    usecols=["team", "player", "game_id", "date", "data_set", "minutes", "matched",
                             "excess_adj", "leverage"])
    s = s[s.matched & (s.minutes > 0)]
    roles = pd.read_csv(dst / "roles.csv")
    s = s.merge(roles[roles.bench_game_share >= 0.5][["team", "player"]], on=["team", "player"])
    out = {}

    # ---- 1. Minutes load ----
    full = quadrants(per_player(s, MIN_MIN, MIN_GAMES))
    pg = s.groupby(["team", "player", "game_id"]).minutes.sum().rename("game_min").reset_index()
    pg["typical"] = pg.groupby(["team", "player"]).game_min.transform("median")
    pg["heavy"] = pg.game_min > pg.typical
    s1 = s.merge(pg[["team", "player", "game_id", "heavy"]], on=["team", "player", "game_id"])
    load = {}
    for name, keep in [("play_more", full[full.quadrant == "play_more"]), ("all", full)]:
        d = s1.merge(keep[["team", "player"]], on=["team", "player"])
        heavy, light = d[d.heavy], d[~d.heavy]
        lo, hi = boot_diff(heavy, light)
        load[name] = {"players": int(len(keep)), "heavy_rate": float(rate(heavy, 0)),
                      "light_rate": float(rate(light, 0)), "diff_lo": lo, "diff_hi": hi,
                      "heavy_minutes": float(heavy.minutes.sum()), "light_minutes": float(light.minutes.sum())}
    out["minutes_load"] = load

    # ---- 2. Backtest (regular season incl. in-season tournament, split at the median game date) ----
    reg = s[~s.data_set.str.contains("Playoffs|Play-In")]
    mid = pd.to_datetime(reg.drop_duplicates("game_id").date).median()
    h1 = reg[pd.to_datetime(reg.date) <= mid]
    h2 = reg[pd.to_datetime(reg.date) > mid]
    a = quadrants(per_player(h1, HALF_MIN, HALF_GAMES))
    b = per_player(h2, HALF_MIN, HALF_GAMES)
    b_raw = per_player(h2, HALF_MIN, HALF_GAMES, prior=0.0)
    m = a.merge(b[["team", "player", "impact", "lm"]], on=["team", "player"], suffixes=("_h1", "_h2"))
    m = m.merge(b_raw[["team", "player", "impact"]].rename(columns={"impact": "raw_h2"}), on=["team", "player"])
    w = m.lm_h2
    slope = float(np.polyfit(m.impact_h1, m.raw_h2, 1, w=np.sqrt(w))[0])
    bt = {"split_date": str(mid.date()), "players": int(len(m)),
          "metric_vs_h2": float(m.impact_h1.corr(m.impact_h2)),
          "coach_trust_vs_h2": float(m.trust.corr(m.impact_h2)),
          "persistence_slope": slope}
    h2_hl = h2[h2.leverage >= HIGH_LEVERAGE]
    groups = {q: h2_hl.merge(a[a.quadrant == q][["team", "player"]], on=["team", "player"])
              for q in ["play_more", "rethink"]}
    for q, d in groups.items():
        bt[f"{q}_players"] = int((a.quadrant == q).sum())
        bt[f"{q}_h2_close_minutes"] = float(d.minutes.sum())
        bt[f"{q}_h2_close_rate"] = float(rate(d, 0))
        bt[f"{q}_h2_mean_impact"] = float(m[m.quadrant == q].impact_h2.mean())
    bt["close_diff_lo"], bt["close_diff_hi"] = boot_diff(groups["play_more"], groups["rethink"])
    out["backtest"] = bt

    # ---- 3. Wins per point of season differential ----
    seg = pd.read_csv(src / "segments.csv", usecols=["team", "game_id", "net_points", "data_set"],
                      dtype={"game_id": str})
    seg = seg[~seg.data_set.str.contains("Playoffs|Play-In")]
    games = seg.groupby(["team", "game_id"]).net_points.sum().reset_index()
    t = games.groupby("team").agg(diff=("net_points", "sum"), wins=("net_points", lambda x: (x > 0).sum()),
                                  n=("net_points", "size")).reset_index()
    out["wins_per_point"] = float(np.polyfit(t["diff"], t["wins"], 1)[0])
    out["wins_fit_r"] = float(t["diff"].corr(t["wins"]))
    # average leverage of close-game bench minutes, to value those points
    hl = s[s.leverage >= HIGH_LEVERAGE]
    out["close_leverage"] = float((hl.leverage * hl.minutes).sum() / hl.minutes.sum())
    (dst / "checks.json").write_text(json.dumps(out, indent=2))
    return out


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
