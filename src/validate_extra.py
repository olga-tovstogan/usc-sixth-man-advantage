"""Item 9: extra integrity checks for the navya-branch additions.

Writes data/processed/<season>/validation_extra.json. Each check reports a
count or share so the deck can cite it; none silently drops data.
"""

import numpy as np
import pandas as pd

A = [f"a{i}" for i in range(1, 6)]
H = [f"h{i}" for i in range(1, 6)]


def run_checks(frame, segments, subs, grid):
    f = frame
    out = {}
    # 1. acting player is on his team's floor for shot/rebound/turnover/foul rows
    act = f[f.event_type.isin(["shot", "rebound", "turnover", "free throw"]) & f.player.str.contains("/")].copy()
    name = act.player.str.split("/", n=1).str[1]
    home = act.team.eq(act.home_team)
    on_a = np.column_stack([act[c].eq(name) for c in A]).any(1)
    on_h = np.column_stack([act[c].eq(name) for c in H]).any(1)
    on = np.where(home, on_h, on_a)
    out["acting_player_on_court_share"] = float(on.mean())
    out["acting_player_off_court_rows"] = int((~on).sum())
    # 2. starters: 5 distinct per side at the first row
    first = f.groupby("game_id").head(1)
    out["games_with_5_distinct_starters_each_side"] = int(
        ((first[A].nunique(axis=1) == 5) & (first[H].nunique(axis=1) == 5)).sum())
    out["games"] = int(f.game_id.nunique())
    # 3. stint lineups are 5 distinct players
    out["segments_with_5_player_lineups"] = float(segments.lineup.str.count('"').eq(10).mean())
    # 4. substitution pairing
    out["sub_out_rows"] = int((f.event_type.eq("substitution") & f["type"].eq("out")).sum())
    out["sub_pairs"] = int(len(subs))
    out["sub_pair_self_swaps"] = int((subs.player_in == subs.player_out).sum())
    # 5. personal fouls never exceed 6
    pf = f.description.str.extract(r"\((\d+) PF\)")[0].astype(float)
    out["max_personal_fouls"] = float(pf.max())
    # 6. possessions per game and side imbalance
    g = segments[segments.is_home].groupby("game_id").possessions.sum()
    out["possessions_per_game"] = {"mean": float(g.mean()), "min": float(g.min()), "max": float(g.max())}
    side = segments[segments.is_home].groupby("game_id")[["team_poss", "opp_poss"]].sum()
    out["game_possession_side_gap_mean"] = float((side.team_poss - side.opp_poss).abs().mean())
    # 7. win-prob grid monotone in margin at every clock
    wide = grid.pivot(index="seconds", columns="margin", values="wp_home")
    out["wp_monotone_in_margin"] = bool((wide.diff(axis=1).iloc[:, 1:] >= -1e-9).all().all())
    # 8. scores never decrease
    s = f[["game_id", "away_score", "home_score"]]
    dec = (s.groupby("game_id")[["away_score", "home_score"]].diff() < 0).any(axis=1)
    out["score_decrease_rows"] = int(dec.sum())
    return out
