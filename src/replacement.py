"""Item 7: value of a reserve versus the specific player he replaced.

For each bench exposure the replaced player is the one paired with the
reserve's latest entry. His expected net rate is his own on-court rate in the
same team x context cell (phase, margin band, opponent starter load), shrunk
toward the team's overall rate in that cell with SHRINK_MIN pseudo-minutes:

    rep_excess = net_points - rate_replaced(cell) * minutes

Summary (per reserve, optionally by entry reason), leverage-weighted:
    rep_lift = 12 * sum(L * rep_excess) / (sum(L * minutes) + PRIOR)
"""

import json

import pandas as pd

from src.metrics import CONTEXT_COLUMNS, add_context

SHRINK_MIN = 30.0
PRIOR = 480.0  # same as the main lift; see docs/validation.md


def player_cell_rates(segments):
    seg = add_context(segments)
    seg = seg[seg.minutes > 0]
    cell = seg.groupby(CONTEXT_COLUMNS)[["minutes", "net_points"]].sum()
    cell_rate = (cell.net_points / cell.minutes).rename("cell_rate")
    on = seg.assign(player=seg.lineup.map(json.loads)).explode("player")
    on = on.groupby(CONTEXT_COLUMNS + ["player"])[["minutes", "net_points"]].sum().reset_index()
    on = on.merge(cell_rate.reset_index(), on=CONTEXT_COLUMNS)
    on["rate"] = (on.net_points + SHRINK_MIN * on.cell_rate) / (on.minutes + SHRINK_MIN)
    return on[CONTEXT_COLUMNS + ["player", "rate", "minutes"]].rename(
        columns={"player": "replaced", "minutes": "replaced_cell_minutes"}), cell_rate.reset_index()


def add_replacement(scored, segments):
    rates, cell_rate = player_cell_rates(segments)
    out = scored.drop(columns=[c for c in ["rate", "replaced_cell_minutes", "cell_rate", "rep_excess"] if c in scored])
    out = out.merge(rates, on=CONTEXT_COLUMNS + ["replaced"], how="left").merge(cell_rate, on=CONTEXT_COLUMNS, how="left")
    out["rate"] = out.rate.fillna(out.cell_rate)  # replaced player never seen in that cell
    out["rep_excess"] = out.net_points - out.rate * out.minutes
    return out


def summarize_replacement(scored, by=("team", "player")):
    s = scored.dropna(subset=["rep_excess"])
    g = s.assign(wm=s.minutes * s.leverage, we=s.rep_excess * s.leverage).groupby(list(by)).agg(
        minutes=("minutes", "sum"), wm=("wm", "sum"), we=("we", "sum"), raw=("rep_excess", "sum"),
        games=("game_id", "nunique"))
    g["rep_lift"] = 12 * g.raw / (g.minutes + PRIOR)
    g["rep_lev_lift"] = 12 * g.we / (g.wm + PRIOR)
    return g.reset_index()
