import pandas as pd
from src.possessions import add_possessions


def test_possessions_counted_inside_segment_rows():
    ev = pd.DataFrame({"game_id": "g", "source_row": [2, 3, 4, 5, 6],
                       "team": ["A", "A", "A", "B", "A"],
                       "event_type": ["shot", "rebound", "shot", "turnover", "free throw"],
                       "type": ["layup", "offensive", "dunk", "bad pass", "1 of 1"]})
    seg = pd.DataFrame({"segment_id": ["g-0001-a", "g-0001-h", "g-0002-a", "g-0002-h"],
                        "game_id": "g", "team": ["A", "B", "A", "B"], "is_home": [False, True, False, True],
                        "source_start_row": [2, 2, 6, 6], "source_end_row": [5, 5, 6, 6]})
    out = add_possessions(seg, ev).set_index("segment_id")
    assert out.loc["g-0001-a", "team_poss"] == 1.0  # 2 FGA - 1 OREB
    assert out.loc["g-0001-h", "team_poss"] == 1.0  # 1 TOV
    assert out.loc["g-0002-a", "team_poss"] == 0.44
    assert out.loc["g-0001-a", "possessions"] == 1.0
