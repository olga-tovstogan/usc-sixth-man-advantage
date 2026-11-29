"""Item 10 (+13, 14): team bench usage profile.

bench_share     share of player-minutes played by game-reserves
hl_bench_share  same, in high-leverage minutes (leverage >= 1.5)
hl_tilt         hl_bench_share / bench_share (<1: coach shortens the bench late and close)
bench_rate_100  reserves' opponent-adjusted excess per 100 possessions on court (sum over reserves)
allocation_r    item 14: corr across the team's eligible reserves of lift vs high-leverage share
reason mix      share of bench entries by tagged reason (item 4)
Item 13 (team-relative trust) is added to trust.csv as hl_share_vs_team.
"""

import json

import numpy as np
import pandas as pd

from src.usage import HIGH_LEVERAGE


def team_profile(segments, scored, trust, subs):
    seg = segments[segments.duration_seconds > 0].copy()
    seg["nb"] = seg.bench_players.map(lambda v: len(json.loads(v)))
    seg["hl"] = seg.leverage >= HIGH_LEVERAGE
    w = seg.duration_seconds
    t = seg.assign(bw=w * seg.nb / 5, w=w, hbw=(w * seg.nb / 5).where(seg.hl, 0), hw=w.where(seg.hl, 0)) \
        .groupby("team")[["bw", "w", "hbw", "hw"]].sum()
    out = pd.DataFrame({"bench_share": t.bw / t.w, "hl_bench_share": t.hbw / t.hw})
    out["hl_tilt"] = out.hl_bench_share / out.bench_share
    m = scored[scored.matched]
    agg = m.groupby("team").agg(ex=("excess_adj", "sum"), poss=("possessions", "sum"))
    out["bench_rate_100"] = 100 * agg.ex / agg.poss
    e = trust[trust.eligible]
    out["allocation_r"] = e.groupby("team").apply(lambda g: g.lift.corr(g.hl_share) if len(g) >= 4 else np.nan,
                                                  include_groups=False)
    out["eligible_reserves"] = e.groupby("team").size()
    mix = subs[subs.in_is_bench].groupby("team").reason.value_counts(normalize=True).unstack(fill_value=0)
    out = out.join(mix.add_prefix("entries_"))
    return out.reset_index()


def add_team_relative_trust(trust):
    t = trust.copy()
    team_mean = t[t.eligible].groupby("team").apply(
        lambda g: np.average(g.hl_share, weights=g.bench_min), include_groups=False)
    t["hl_share_vs_team"] = t.hl_share / t.team.map(team_mean)
    return t
