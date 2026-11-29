import pandas as pd
from src.opponent import player_ratings, add_opponent_strength


def test_ratings_shrink_and_strength_averages_five():
    seg = pd.DataFrame({"lineup": ['["a","b","c","d","e"]'], "opponent_lineup": ['["a","b","c","d","e"]'],
                        "net_points": [20], "possessions": [2000.0]})
    r = player_ratings(seg)
    assert r.loc["a", "rating"] == 0.5  # 100*20/(2000+2000)
    assert add_opponent_strength(seg, r).opp_strength.iloc[0] == 0.5
