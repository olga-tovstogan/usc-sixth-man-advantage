"""Item 11 (+15): role consistency and lineup fit.

entry groups: planned = rest, timeout, quarter_start; unplanned = foul_trouble,
opponent_run (item 15 "emergency readiness"); garbage_time is left out.
Lineup fit: a reserve's opponent-adjusted excess per 12 while sharing the floor
with each game-starter teammate, shrunk with FIT_PRIOR minutes.
Both splits get a split-half repeatability check: the within-player gap
(unplanned - planned, or pair fit - player mean) correlated across halves.
"""

import json

import numpy as np
import pandas as pd

GROUPS = {"rest": "planned", "timeout": "planned", "quarter_start": "planned",
          "foul_trouble": "unplanned", "opponent_run": "unplanned"}
PRIOR = 120.0
FIT_PRIOR = 60.0


def _halves(m):
    o = m.sort_values("date").drop_duplicates(["team", "player", "game_id"])[["team", "player", "game_id"]]
    o["half"] = o.groupby(["team", "player"]).cumcount() % 2
    return m.merge(o, on=["team", "player", "game_id"])


def entry_split(scored, min_each=30.0):
    m = scored[scored.matched].assign(group=lambda d: d.entry_reason.map(GROUPS)).dropna(subset=["group"])
    g = m.groupby(["team", "player", "group"])[["minutes", "excess_adj"]].sum().unstack("group")
    rate = 12 * g["excess_adj"] / (g["minutes"] + PRIOR)
    out = pd.DataFrame({"planned_lift": rate["planned"], "unplanned_lift": rate["unplanned"],
                        "planned_min": g["minutes"]["planned"], "unplanned_min": g["minutes"]["unplanned"]})
    h = _halves(m).groupby(["team", "player", "half", "group"])[["minutes", "excess_adj"]].sum().unstack("group")
    r = 12 * h["excess_adj"] / h["minutes"]
    gap = (r["unplanned"] - r["planned"]).unstack("half")
    ok = (h["minutes"]["unplanned"].unstack("half") >= min_each / 2).all(axis=1)
    gap = gap[ok].dropna()
    return out.reset_index(), {"reserves": int(len(gap)), "unplanned_gap_half_r": float(gap[0].corr(gap[1]))}


def lineup_fit(scored, segments):
    m = scored[scored.matched][["segment_id", "team", "player", "game_id", "date", "minutes", "excess_adj"]]
    lu = segments.set_index("segment_id").lineup.map(json.loads)
    sb = segments.set_index("segment_id").bench_players.map(json.loads)
    starters_on = (lu.map(set) - sb.map(set)).map(sorted)
    m = m.assign(mate=m.segment_id.map(starters_on)).explode("mate").dropna(subset=["mate"])
    pm = m.groupby(["team", "player"])[["minutes", "excess_adj"]].sum()
    mean = (pm.excess_adj / pm.minutes).rename("player_rate")
    p = m.groupby(["team", "player", "mate"])[["minutes", "excess_adj"]].sum().reset_index()
    p = p.merge(mean.reset_index(), on=["team", "player"])
    p["fit"] = 12 * (p.excess_adj - p.player_rate * p.minutes) / (p.minutes + FIT_PRIOR)  # vs his own average
    p["pair_lift"] = 12 * p.excess_adj / (p.minutes + FIT_PRIOR)
    # repeatability of pair fit
    h = _halves(m).groupby(["team", "player", "mate", "half"])[["minutes", "excess_adj"]].sum()
    hp = h.groupby(["team", "player", "half"]).sum()
    rel = (h.excess_adj / h.minutes) - (hp.excess_adj / hp.minutes).reindex(h.index.droplevel("mate")).to_numpy()
    rel = rel.unstack("half")
    ok = h.minutes.unstack("half").ge(40).all(axis=1)
    rel = rel[ok].dropna()
    return p, {"pairs": int(len(rel)), "fit_half_r": float(rel[0].corr(rel[1]))}
