import numpy as np
import pandas as pd
import pytest

from src.decision_value import (moment_bands, movable_minutes, team_wp, to_wins, wp_gain)


def logistic_grid():
    m, s = np.meshgrid(np.arange(-40, 41), np.arange(0, 2881, 6))
    grid = pd.DataFrame({"margin": m.ravel(), "seconds": s.ravel()})
    grid["wp_home"] = 1 / (1 + np.exp(-grid.margin / np.sqrt(grid.seconds / 60 + 1)))
    return grid


def test_movable_minutes_caps_at_receivers_own_minutes():
    close = pd.DataFrame({"team": ["A", "A", "A", "B"], "player": ["r", "p", "k", "r2"],
                          "minutes": [30.0, 10.0, 50.0, 20.0]})
    labels = pd.DataFrame({"team": ["A", "A", "A", "B"], "player": ["r", "p", "k", "r2"],
                           "quadrant": ["rethink", "play_more", "keep", "rethink"]})
    out = movable_minutes(close, labels).set_index("team")
    assert out.loc["A", "movable_minutes"] == 10  # receiver played 10, so at most 10 more
    assert out.loc["B", "movable_minutes"] == 0   # no "play more" reserve to receive minutes


def test_to_wins_scales_by_stakes_and_points_per_win():
    assert to_wins(38.0, 2.0, 1 / 38) == pytest.approx(2.0)


def test_team_wp_is_symmetric_and_rises_with_margin():
    grid = logistic_grid()
    assert team_wp(grid, 0, 300) == pytest.approx(0.5)
    assert team_wp(grid, 5, 300) == pytest.approx(1 - team_wp(grid, -5, 300))
    assert team_wp(grid, 6, 300) > team_wp(grid, 2, 300)


def test_wp_gain_grows_with_gap_and_with_late_close_games():
    grid = logistic_grid()
    _, late, pts = wp_gain(grid, -2, 300, 3.0)
    _, early, _ = wp_gain(grid, -2, 2400, 3.0)
    _, blowout, _ = wp_gain(grid, -25, 300, 3.0)
    assert pts == pytest.approx(3.0 * 4.3 / 12)
    assert late > early > 0 and late > blowout
    assert wp_gain(grid, -2, 300, -3.0)[1] == pytest.approx(-late)


def test_wp_gain_window_is_capped_by_time_left():
    assert wp_gain(logistic_grid(), 0, 60, 12.0)[2] == pytest.approx(1.0)


@pytest.mark.parametrize("minutes_left,margin,phase,band", [
    (3, 0, ["Q4 late"], "Within 5"), (6, -6, ["Q4 late"], "Trailing 6–15"),
    (10, 16, ["Q4 early"], "Leading 16+"), (20, -20, ["Q3"], "Trailing 16+"), (40, 8, ["Q1", "Q2"], "Leading 6–15")])
def test_moment_bands_match_metric_context(minutes_left, margin, phase, band):
    assert moment_bands(minutes_left, margin) == (phase, band)
