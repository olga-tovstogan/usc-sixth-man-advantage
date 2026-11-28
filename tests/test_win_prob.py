import numpy as np
import pytest
import pandas as pd

from src import win_prob


def test_clock_seconds_parses_hms_and_ms():
    assert win_prob.clock_seconds(pd.Series(["0:11:26", "0:00:04"])).tolist() == [686, 4]
    assert win_prob.clock_seconds(pd.Series(["11:26"])).tolist() == [686]


def test_game_seconds_remaining_regulation_and_overtime():
    got = win_prob.game_seconds_remaining([1, 4, 5], [720, 30, 300])
    assert got.tolist() == [2880, 30, 300]


def test_load_states_labels_outcome_and_drops_ties(tmp_path):
    rows = [
        (1, 1, "0:12:00", 0, 0), (1, 4, "0:00:10", 100, 98), (1, 4, "0:00:00", 102, 98),
        (2, 1, "0:12:00", 0, 0), (2, 4, "0:00:00", 90, 95),
        (3, 1, "0:12:00", 0, 0), (3, 4, "0:00:00", 90, 90),
    ]
    path = tmp_path / "season.csv"
    pd.DataFrame(rows, columns=win_prob.COLUMNS).to_csv(path, index=False)
    states = win_prob.load_states(path)
    assert set(states["game_id"]) == {1, 2}
    assert states.groupby("game_id")["home_win"].first().to_dict() == {1: 1, 2: 0}
    late = states[(states.game_id == 1) & (states.seconds == 10)]
    assert late["margin"].item() == 2


def test_fit_is_monotone_in_margin():
    rng = np.random.default_rng(0)
    n = 20000
    seconds = rng.uniform(0, 2880, n)
    margin = rng.integers(-20, 21, n)
    p = 1 / (1 + np.exp(-margin / np.sqrt(seconds / 60 + 1)))
    states = pd.DataFrame({"margin": margin, "seconds": seconds,
                           "home_win": (rng.uniform(size=n) < p).astype(int)})
    model = win_prob.fit(states)
    wp = win_prob.predict(model, np.arange(-20, 21), np.full(41, 120.0))
    assert np.all(np.diff(wp) >= 0)
    assert wp[-1] > 0.9 and wp[0] < 0.1


def test_leverage_is_higher_in_close_late_states():
    m, s = np.meshgrid(win_prob.MARGIN_RANGE, win_prob.SECONDS_GRID)
    grid = pd.DataFrame({"margin": m.ravel(), "seconds": s.ravel()})
    grid["wp_home"] = 1 / (1 + np.exp(-grid["margin"] / np.sqrt(grid["seconds"] / 60 + 1)))
    lev = win_prob.leverage_from_grid(grid).set_index(["seconds", "margin"])["swing"]
    assert lev[(60, 0)] > lev[(2400, 0)]
    assert lev[(60, 0)] > lev[(60, 20)]


def test_add_segment_context_uses_team_perspective():
    m, s = np.meshgrid(win_prob.MARGIN_RANGE, win_prob.SECONDS_GRID)
    grid = pd.DataFrame({"margin": m.ravel(), "seconds": s.ravel()})
    grid["wp_home"] = 1 / (1 + np.exp(-grid["margin"] / np.sqrt(grid["seconds"] / 60 + 1)))
    grid["leverage"] = 1.0
    segments = pd.DataFrame({
        "is_home": [True, False], "period": [4, 4], "start_remaining_seconds": [120, 120],
        "end_remaining_seconds": [60, 60], "entry_margin": [3, -3], "net_points": [2, -2]})
    out = win_prob.add_segment_context(segments, grid)
    assert out["wp_start"].iloc[0] > 0.5 > out["wp_start"].iloc[1]
    assert out["wp_start"].sum() == pytest.approx(1)
    assert out["wpa"].iloc[0] > 0 > out["wpa"].iloc[1]
    assert out["wpa"].iloc[0] == pytest.approx(-out["wpa"].iloc[1])
    assert (out["leverage"] == 1).all()
