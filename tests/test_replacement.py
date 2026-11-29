import pandas as pd
from src.replacement import add_replacement


def test_replaced_player_rate_is_shrunk_toward_cell():
    seg = pd.DataFrame({"segment_id": ["1", "2"], "game_id": ["g1", "g2"], "team": "T", "data_set": "R",
                        "period": 1, "start_remaining_seconds": 700, "duration_seconds": [1800, 1800],
                        "entry_margin": 0, "net_points": [30, 0], "opponent_starters": 5,
                        "lineup": ['["s","a","b","c","d"]', '["r","a","b","c","d"]'],
                        "bench_players": ['[]', '["r"]']})
    sc = pd.DataFrame({"team": "T", "data_set": "R", "phase": "Q1", "margin_band": "Within 5",
                       "opponent_starter_band": "3–5 starters", "replaced": ["s"], "net_points": [0],
                       "minutes": [30.0]})
    out = add_replacement(sc, seg)
    # s: 30 pts in 30 min, cell rate 0.5/min -> (30 + 30*0.5)/(30+30) = 0.75/min
    assert out.rate.iloc[0] == 0.75
    assert out.rep_excess.iloc[0] == -22.5
