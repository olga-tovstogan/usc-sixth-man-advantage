import pandas as pd
import pytest

from src.reliability import split_halves


def scored_fixture(n_games=6):
    return pd.DataFrame({
        "team": "T", "player": "P", "game_id": [f"g{i}" for i in range(n_games)],
        "date": [f"2025-11-{i + 10:02d}" for i in range(n_games)],
        "segment_id": [f"s{i}" for i in range(n_games)], "minutes": 5.0,
        "excess_points": 1.0, "matched": [True] * (n_games - 1) + [False], "baseline_games": 3,
    })


def test_alternating_split_uses_reserve_game_order_and_only_matched_rows():
    halves = split_halves(scored_fixture(), "alternating")
    assert len(halves) == 5
    assert halves.sort_values("date")["half"].tolist() == [0, 1, 0, 1, 0]


def test_chronological_split_puts_later_games_in_second_half():
    halves = split_halves(scored_fixture(7), "chronological")
    assert halves.sort_values("date")["half"].tolist() == [0, 0, 0, 1, 1, 1]


def test_unknown_split_is_rejected():
    with pytest.raises(ValueError):
        split_halves(scored_fixture(), "random")
