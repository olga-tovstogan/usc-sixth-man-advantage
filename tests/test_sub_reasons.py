import pandas as pd
from src.sub_reasons import attach_entry_reason, _elapsed


def test_elapsed_handles_overtime():
    assert list(_elapsed([1, 4, 5], [720, 0, 300])) == [0, 2880, 2880]


def test_exposure_takes_latest_entry_reason():
    subs = pd.DataFrame({"game_id": "g", "player_in": ["x", "x"], "in_row": [10, 50],
                         "reason": ["rest", "foul_trouble"], "player_out": ["s1", "s2"]})
    scored = pd.DataFrame({"game_id": "g", "player": ["x", "x", "x"], "source_start_row": [11, 40, 51]})
    assert attach_entry_reason(scored, subs).entry_reason.tolist() == ["rest", "rest", "foul_trouble"]
