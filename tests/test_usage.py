import pandas as pd
from src.usage import trust_table


def test_quadrants_use_impact_sign_and_median_trust():
    scored = pd.DataFrame({"team": "T", "player": ["a", "a", "b", "b", "c", "d"],
                           "minutes": [10, 10, 10, 10, 20, 20], "leverage": [2, 2, 0.5, 0.5, 2, 0.5],
                           "game_id": list("gghhij"), "segment_id": list("123456"), "matched": True,
                           "excess_points": 1.0, "baseline_games": 3})
    summary = pd.DataFrame({"team": "T", "player": list("abcd"), "lift": [1, 1, -1, -1],
                            "eligible": [True, True, True, True]})
    q = trust_table(scored, summary).set_index("player").quadrant
    assert q.to_dict() == {"a": "Trusted and delivering", "b": "Underused",
                           "c": "Overtrusted", "d": "Low-leverage role fits"}
