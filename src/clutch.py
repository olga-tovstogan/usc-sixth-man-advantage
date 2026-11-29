"""Item 8: confidence bands for the replacement metric and an honest clutch test.

1. rep_lev_lift band: 90% game-cluster bootstrap (games resampled with
   replacement, 300 draws, fixed seed per reserve), benchmarks held fixed.
2. Clutch gap per reserve = raw rate (per 12) at leverage >= 1.5 minus raw rate
   below it, bootstrap band by game.
3. League test: is the clutch gap a repeatable trait? Correlate each reserve's
   gap between alternating halves of his games. Near-zero r means coaches
   should read single-season "clutch" splits as noise.
"""

import hashlib

import numpy as np
import pandas as pd

from src.replacement import PRIOR
from src.usage import HIGH_LEVERAGE

REPS = 300


def _seed(*parts):
    return int.from_bytes(hashlib.sha256("|".join(map(str, parts)).encode()).digest()[:4], "big")


def _games(s):
    s = s.assign(hl=s.leverage >= HIGH_LEVERAGE, wm=s.minutes * s.leverage, we=s.rep_excess * s.leverage)
    g = s.groupby(["game_id", "hl"])[["minutes", "rep_excess", "wm", "we"]].sum().unstack(fill_value=0)
    return g


def player_bands(scored, min_games=5):
    s = scored.dropna(subset=["rep_excess"])
    rows = []
    for (team, player), grp in s.groupby(["team", "player"]):
        g = _games(grp)
        if len(g) < min_games:
            continue
        rng = np.random.default_rng(_seed(team, player))
        idx = rng.integers(0, len(g), size=(REPS, len(g)))
        a = {c: g[c].to_numpy() for c in g.columns}
        z = np.zeros(len(g))
        col = lambda k, h: a.get((k, h), z)
        wm, we = col("wm", True) + col("wm", False), col("we", True) + col("we", False)
        lev = 12 * we[idx].sum(1) / (wm[idx].sum(1) + PRIOR)
        hm, he, lm, le = col("minutes", True), col("rep_excess", True), col("minutes", False), col("rep_excess", False)
        with np.errstate(invalid="ignore", divide="ignore"):
            gap = 12 * he[idx].sum(1) / hm[idx].sum(1) - 12 * le[idx].sum(1) / lm[idx].sum(1)
            point_gap = 12 * he.sum() / hm.sum() - 12 * le.sum() / lm.sum()
        rows.append({"team": team, "player": player, "games": len(g),
                     "rep_lev_lift": 12 * we.sum() / (wm.sum() + PRIOR),
                     "rep_lower": np.quantile(lev, 0.05), "rep_upper": np.quantile(lev, 0.95),
                     "hl_minutes": hm.sum(), "clutch_gap": point_gap,
                     "gap_lower": np.nanquantile(gap, 0.05) if np.isfinite(gap).any() else np.nan,
                     "gap_upper": np.nanquantile(gap, 0.95) if np.isfinite(gap).any() else np.nan})
    return pd.DataFrame(rows)


def clutch_repeatability(scored, min_hl_minutes_each=20.0):
    s = scored.dropna(subset=["rep_excess"]).sort_values("date")
    order = s.drop_duplicates(["team", "player", "game_id"])[["team", "player", "game_id"]]
    order["half"] = order.groupby(["team", "player"]).cumcount() % 2
    s = s.merge(order, on=["team", "player", "game_id"])
    s["hl"] = s.leverage >= HIGH_LEVERAGE
    g = s.groupby(["team", "player", "half", "hl"])[["minutes", "rep_excess"]].sum().unstack("hl")
    rate = 12 * g["rep_excess"] / g["minutes"]
    gap = (rate[True] - rate[False]).unstack("half")
    hm = g["minutes"][True].unstack("half")
    ok = (hm >= min_hl_minutes_each).all(axis=1)
    gap = gap[ok].dropna()
    overall = (12 * g["rep_excess"].sum(axis=1) / g["minutes"].sum(axis=1)).unstack("half")[ok].dropna()
    return {"reserves": int(len(gap)), "clutch_gap_half_r": float(gap[0].corr(gap[1])),
            "overall_rate_half_r": float(overall[0].corr(overall[1])),
            "min_hl_minutes_each_half": min_hl_minutes_each}
