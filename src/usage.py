"""Item 3: is a reserve's trust in high-leverage minutes in line with his impact?

trust  = share of a reserve's bench minutes played at leverage >= HIGH_LEVERAGE
impact = his shrunk context-matched lift (src.metrics), deliberately the
         unweighted one so the two axes are not built from the same leverage.
Quadrant cut-offs: impact 0 (the context baseline) and the median trust of
eligible reserves. Labels are prompts for review, not verdicts.
"""

import numpy as np
import pandas as pd

HIGH_LEVERAGE = 1.5  # ~12.5% of all 2025-26 minutes
# Item 6, chosen out of sample (src.reliability high-leverage prior check):
# early-season high-leverage lift best predicts late-season with a 120-minute prior.
HL_PRIOR_MINUTES = 120.0
HL_MIN_MINUTES = 30.0  # 274 of 489 reserves; median reserve has only ~39 matched HL minutes


def trust_table(scored, summary):
    s = scored.assign(hl_min=scored["minutes"].where(scored["leverage"] >= HIGH_LEVERAGE, 0.0))
    t = s.groupby(["team", "player"]).agg(bench_min=("minutes", "sum"), hl_min=("hl_min", "sum")).reset_index()
    t["hl_share"] = t.hl_min / t.bench_min
    out = summary.merge(t, on=["team", "player"], how="left")
    from src.metrics import summarize
    hl = summarize(scored.loc[scored["leverage"] >= HIGH_LEVERAGE].assign(
        excess_points=lambda d: d["excess_adj"] if "excess_adj" in d else d["excess_points"]),
        prior_minutes=HL_PRIOR_MINUTES, min_minutes=HL_MIN_MINUTES, min_games=5, bootstrap_repetitions=300)
    hl = hl[["team", "player", "lift", "lower", "upper", "matched_minutes", "eligible"]].rename(columns={
        "lift": "hl_lift", "lower": "hl_lower", "upper": "hl_upper", "matched_minutes": "hl_matched_minutes",
        "eligible": "hl_eligible"})
    out = out.merge(hl, on=["team", "player"], how="left")
    out["hl_eligible"] = out["hl_eligible"].fillna(False).astype(bool)
    elig = out.eligible.astype(bool)
    cut = out.loc[elig, "hl_share"].median()
    good, trusted = out.lift > 0, out.hl_share >= cut
    out["quadrant"] = np.select([good & trusted, good & ~trusted, ~good & trusted],
                                ["Trusted and delivering", "Underused", "Overtrusted"], "Low-leverage role fits")
    out.loc[~elig, "quadrant"] = "Not enough minutes"
    out["hl_share_cut"] = cut
    return out


def shot_map(frame, segments, players):
    """Own-team shots while a given reserve is on court, with segment leverage.

    Coordinates folded onto one half court: x = feet from baseline (0-47),
    y = feet across (0-50). Source x/y are 0-100 percentages of the full court.
    """
    frame = frame.assign(area_detail=frame["area_detail"]) if "area_detail" in frame else frame.assign(area_detail="")  # absent before 2025-26
    shots = frame.loc[frame.event_type.isin(["shot", "heave"]),
                      ["game_id", "source_row", "team", "player", "result", "type",
                       "shot_distance", "original_x", "original_y", "area_detail"]].copy()
    x = pd.to_numeric(shots.original_x, errors="coerce")
    y = pd.to_numeric(shots.original_y, errors="coerce")
    far = x > 50
    shots["x_ft"] = np.where(far, 100 - x, x) * 0.94
    shots["y_ft"] = np.where(far, 100 - y, y) * 0.50
    shots["made"] = shots.result.eq("made")
    shots["shooter"] = shots.player.str.split("/", n=1).str[-1]
    seg = segments[["segment_id", "game_id", "team", "source_start_row", "source_end_row",
                    "leverage", "bench_players", "period", "start_remaining_seconds"]].sort_values("source_start_row")
    hit = pd.merge_asof(shots.sort_values("source_row"), seg, left_on="source_row",
                        right_on="source_start_row", by=["game_id", "team"], direction="backward")
    hit = hit[hit.source_row <= hit.source_end_row]
    hit["reserve"] = hit.bench_players.map(lambda v: [p for p in eval(v) if p in players])  # JSON list of names
    hit = hit.explode("reserve").dropna(subset=["reserve"])
    return hit[["game_id", "team", "reserve", "shooter", "x_ft", "y_ft", "made", "type",
                "shot_distance", "area_detail", "leverage", "period"]].reset_index(drop=True)
