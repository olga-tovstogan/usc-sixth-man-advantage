"""Add possession estimates to reconstructed segments.

possessions = FGA - OREB + TOV + 0.44 * FTA, counted per team from event rows
whose source row falls inside the segment's [source_start_row, source_end_row].
Team possessions in a segment are averaged over both sides (they differ by at
most about one), the usual convention for per-100 ratings.
"""

import numpy as np
import pandas as pd


def event_counts(frame):
    """Per source row: the acting team and its possession components."""
    e = frame[["game_id", "source_row", "team", "event_type", "type"]].copy()
    fga = e.event_type.isin(["shot", "heave"])
    fta = e.event_type.eq("free throw")
    oreb = e.event_type.eq("rebound") & e["type"].eq("offensive")
    tov = e.event_type.eq("turnover")
    e["poss"] = fga.astype(float) - oreb + tov + 0.44 * fta
    return e.loc[e.team.ne("") & (fga | fta | oreb | tov), ["game_id", "source_row", "team", "poss"]]


def add_possessions(segments, frame):
    ev = event_counts(frame).sort_values("source_row")
    seg = segments[["segment_id", "game_id", "team", "source_start_row", "source_end_row"]]
    seg = seg.sort_values("source_start_row")
    hit = pd.merge_asof(ev, seg, left_on="source_row", right_on="source_start_row",
                        by=["game_id", "team"], direction="backward")
    hit = hit[hit.source_row <= hit.source_end_row]
    own = hit.groupby("segment_id")["poss"].sum()
    out = segments.copy()
    out["team_poss"] = out.segment_id.map(own).fillna(0.0)
    # opponent's segment shares the same id stem (…-a / …-h)
    stem = out.segment_id.str[:-2]
    opp = out.assign(stem=stem).set_index(["stem", "is_home"])["team_poss"]
    out["opp_poss"] = [opp.get((s, not h), np.nan) for s, h in zip(stem, out.is_home)]
    out["possessions"] = (out.team_poss + out.opp_poss) / 2
    return out
