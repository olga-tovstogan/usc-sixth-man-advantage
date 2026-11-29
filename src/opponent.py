"""Item 5: opponent lineup strength adjustment.

Player rating = on-court net points per 100 possessions over the whole season,
shrunk toward 0 with PRIOR_POSS pseudo-possessions. Opponent lineup strength =
mean rating of the five opponents on court. A bench exposure facing a lineup
stronger than the usual opponents in its context cell gets credit:

    excess_adj = excess_points + (opp_strength - cell_mean_opp_strength) * poss / 100

cell = the same team x context cell the lift baseline matches on.
"""

import json

import numpy as np
import pandas as pd

PRIOR_POSS = 2000.0


def player_ratings(segments):
    s = segments[["lineup", "net_points", "possessions"]].copy()
    s["player"] = s.lineup.map(json.loads)
    s = s.explode("player").groupby("player")[["net_points", "possessions"]].sum()
    s["rating"] = 100 * s.net_points / (s.possessions + PRIOR_POSS)
    return s


def add_opponent_strength(segments, ratings):
    r = ratings["rating"]
    out = segments.copy()
    out["opp_strength"] = out.opponent_lineup.map(lambda v: float(np.mean([r.get(p, 0.0) for p in json.loads(v)])))
    return out


def adjust_scored(scored, segments):
    from src.metrics import CONTEXT_COLUMNS, add_context
    seg = add_context(segments)
    seg = seg[seg.minutes > 0]
    w = seg.minutes
    cell = (seg.opp_strength * w).groupby([seg[c] for c in CONTEXT_COLUMNS]).sum() / w.groupby([seg[c] for c in CONTEXT_COLUMNS]).sum()
    cell = cell.rename("cell_opp_strength").reset_index()
    extra = segments[["segment_id", "opp_strength", "possessions"]]
    out = scored.drop(columns=[c for c in ["opp_strength", "possessions", "cell_opp_strength"] if c in scored]) \
        .merge(extra, on="segment_id", how="left").merge(cell, on=CONTEXT_COLUMNS, how="left")
    out["excess_adj"] = out.excess_points + (out.opp_strength - out.cell_opp_strength) * out.possessions / 100
    return out
