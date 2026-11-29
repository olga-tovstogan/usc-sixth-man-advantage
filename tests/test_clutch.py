import pandas as pd
from src.clutch import player_bands


def test_band_brackets_point_estimate_and_gap_sign():
    rows = []
    for g in range(8):
        rows += [{"team": "T", "player": "p", "game_id": str(g), "minutes": 6.0, "leverage": 2.0, "rep_excess": 2.0},
                 {"team": "T", "player": "p", "game_id": str(g), "minutes": 6.0, "leverage": 0.5, "rep_excess": -1.0 - g % 2}]
    b = player_bands(pd.DataFrame(rows)).iloc[0]
    assert b.rep_lower <= b.rep_lev_lift <= b.rep_upper
    assert b.clutch_gap > 0 and b.gap_lower > 0
