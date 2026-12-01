"""Item 4: tag the likely reason for every substitution.

Subs arrive as paired rows (type=out, then type=in) per team; within one team,
clock and stoppage the k-th exit pairs with the k-th entry. Each pair gets
boolean flags and one primary reason, checked in this order:

quarter_start  clock at the period's full length
garbage_time   Q4/OT and entry leverage < 0.25
foul_trouble   exiting player at/over the PF limit for the period
               (2 in Q1, 3 in Q2, 4 in Q3, 5 in Q4/OT), counted from "(N PF)"
opponent_run   opponent outscored the team by 6+ over the previous 3 game minutes
timeout        a timeout was logged at the same clock before the sub
rest           none of the above (routine rotation)

These are rule-based inferences from the log, not stated coaching intent.
"""

import re

import numpy as np
import pandas as pd

from src.validation import period_length
from src.win_prob import _lookup, game_seconds_remaining

PF_LIMIT = {1: 2, 2: 3, 3: 4}
RUN_WINDOW, RUN_POINTS = 180, 6
ORDER = ["quarter_start", "garbage_time", "foul_trouble", "opponent_run", "timeout"]


def _elapsed(period, remaining):
    period = np.asarray(period)
    before = np.where(period <= 4, (period - 1) * 720, 2880 + (period - 5) * 300)
    length = np.where(period <= 4, 720, 300)
    return before + length - np.asarray(remaining)


def tag_substitutions(frame, grid):
    f = frame[["game_id", "source_row", "period", "remaining_seconds", "team", "event_type", "type",
               "player", "entered", "left", "description", "away_score", "home_score",
               "away_team", "home_team", "a1", "a2", "a3", "a4", "a5", "h1", "h2", "h3", "h4", "h5"]].copy()
    f["elapsed"] = _elapsed(f.period, f.remaining_seconds)
    f["name"] = f.player.str.split("/", n=1).str[-1]

    # running personal-foul count per player (description "(N PF)")
    pf = f.description.str.extract(r"\((\d+) PF\)")[0].astype(float)
    f["pf"] = pf.where(f.event_type.eq("foul"))
    f["pf"] = f.groupby(["game_id", "name"])["pf"].ffill().fillna(0)

    first = f.groupby("game_id").head(1).set_index("game_id")
    starters = {g: set(r[["a1", "a2", "a3", "a4", "a5", "h1", "h2", "h3", "h4", "h5"]]) for g, r in first.iterrows()}

    subs = f[f.event_type.eq("substitution")].copy()
    subs["k"] = subs.groupby(["game_id", "team", "period", "remaining_seconds", "type"]).cumcount()
    key = ["game_id", "team", "period", "remaining_seconds", "k"]
    outs = subs[subs.type.isin(["out", "sub"])][key + ["source_row", "left"]].rename(columns={"left": "player_out", "source_row": "out_row"})
    ins = subs[subs.type.isin(["in", "sub"])][key + ["source_row", "entered", "elapsed", "away_score", "home_score",
                                          "away_team", "home_team"]].rename(columns={"entered": "player_in", "source_row": "in_row"})
    p = ins.merge(outs, on=key, how="inner")

    # foul count of the exiting player at the moment of the sub
    pf_at = f[["game_id", "source_row", "name", "pf"]].sort_values("source_row").astype({"name": "str"})
    p["player_out"] = p.player_out.astype("str")
    p = pd.merge_asof(p.sort_values("out_row"), pf_at.rename(columns={"name": "player_out", "source_row": "out_row"}),
                      on="out_row", by=["game_id", "player_out"], direction="backward")
    p["pf"] = p.pf.fillna(0)

    home = p.team.eq(p.home_team)
    p["margin"] = np.where(home, p.home_score - p.away_score, p.away_score - p.home_score)
    secs = game_seconds_remaining(p.period, p.remaining_seconds)
    lk = _lookup(grid, np.where(home, p.margin, -p.margin), secs)
    p["leverage"] = lk["leverage"].to_numpy()

    # opponent run: score at elapsed - window from the game's score timeline
    timeline = f[["game_id", "elapsed", "away_score", "home_score"]].sort_values("elapsed")
    back = p[["game_id", "in_row"]].assign(elapsed=p.elapsed - RUN_WINDOW).sort_values("elapsed")
    back = pd.merge_asof(back, timeline, on="elapsed", by="game_id", direction="backward").set_index("in_row")
    a0 = p.in_row.map(back.away_score).fillna(0)
    h0 = p.in_row.map(back.home_score).fillna(0)
    opp_pts = np.where(home, p.away_score - a0, p.home_score - h0)
    own_pts = np.where(home, p.home_score - h0, p.away_score - a0)
    p["run_against"] = opp_pts - own_pts

    to = f[f.event_type.eq("timeout")][["game_id", "period", "remaining_seconds", "source_row"]]
    to = to.groupby(["game_id", "period", "remaining_seconds"]).source_row.min().rename("to_row").reset_index()
    p = p.merge(to, on=["game_id", "period", "remaining_seconds"], how="left")

    limit = p.period.map(PF_LIMIT).fillna(5)
    p["quarter_start"] = p.remaining_seconds.eq(p.period.map(period_length))
    p["garbage_time"] = (p.period >= 4) & (p.leverage < 0.25)
    p["foul_trouble"] = p.pf >= limit
    p["opponent_run"] = p.run_against >= RUN_POINTS
    p["timeout"] = p.to_row.lt(p.in_row).fillna(False)
    p["reason"] = np.select([p[c] for c in ORDER], ORDER, "rest")
    p["in_is_bench"] = [pl not in starters[g] for g, pl in zip(p.game_id, p.player_in)]
    p["out_is_starter"] = [pl in starters[g] for g, pl in zip(p.game_id, p.player_out)]
    cols = ["game_id", "team", "period", "remaining_seconds", "in_row", "player_in", "player_out",
            "in_is_bench", "out_is_starter", "margin", "leverage", "pf", "run_against", *ORDER, "reason"]
    return p[cols].sort_values(["game_id", "in_row"]).reset_index(drop=True)


def attach_entry_reason(scored, subs):
    """Label each bench exposure with the reason and replaced player of that player's latest entry."""
    ent = subs[["game_id", "player_in", "in_row", "reason", "player_out"]].rename(
        columns={"player_in": "player", "reason": "entry_reason", "player_out": "replaced"}).astype({"player": "str"}).sort_values("in_row")
    s = scored.astype({"player": "str"}).sort_values("source_start_row")
    out = pd.merge_asof(s, ent, left_on="source_start_row", right_on="in_row",
                        by=["game_id", "player"], direction="backward")
    return out.drop(columns="in_row").sort_index()
