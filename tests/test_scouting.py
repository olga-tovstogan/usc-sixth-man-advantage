"""Pregame 'From past games': which games are shown, and which notes repeat."""

import pandas as pd

from src.scouting_ui import notes, past_games


def test_past_games_meetings_or_last_five():
    games = pd.DataFrame({"game_id": list("abcdefg"), "date": [f"2026-01-0{i}" for i in range(1, 8)],
                          "home_team": ["A", "B", "A", "C", "A", "D", "A"],
                          "away_team": ["B", "A", "C", "A", "D", "A", "E"]})
    met, ok = past_games(games, "A", "B")
    assert ok and list(met.game_id) == ["b", "a"]  # newest first
    fallback, ok = past_games(games, "A", "E")  # met once: last five games instead
    assert not ok and list(fallback.game_id) == ["g", "f", "e", "d", "c"]


def test_notes_need_a_pattern_twice():
    calls = pd.DataFrame({"player_in": ["X", "X", "Y"], "our_pick": ["P", "P", "Q"]})
    out = notes(calls)
    assert len(out) == 1 and "2 times" in out[0] and "X" in out[0] and "P" in out[0]
    assert notes(calls.iloc[[0, 2]]) == []
