"""Game replay: verdict rules, drama measures, clocks, and the replay tab on the committed deploy data."""

from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from src.game_replay import EDGE, drama, judge, rank
from src.replay_ui import clock, interval_summary, period_clock, periods, step_index, wp_at

REPO = Path(__file__).resolve().parents[1]
REPLAY = REPO / "deploy" / "2025-2026" / "replay"


def test_judge_verdicts():
    ranked = pd.Series({"A": 2.0, "B": 1.0, "C": 0.2}).sort_values(ascending=False)
    # coach chose the best available reserve
    assert judge("A", ranked, {"A", "B"})[0] == "match"
    # within EDGE of the best counts as the same call
    assert judge("B", pd.Series({"A": 1.2, "B": 1.0}), {"A", "B"})[:2] == ("match", "B")
    # a clearly better reserve was on the bench
    verdict, pick, coach, gap = judge("C", ranked, {"A", "C"})
    assert (verdict, pick) == ("ours", "A") and gap == pytest.approx(1.8)
    # the best-ranked player was not on the bench: only available reserves count
    assert judge("C", ranked, {"B", "C"})[1] == "B"
    # nobody clears the edge
    assert judge("C", pd.Series({"C": 0.3, "D": 0.1}), {"C", "D"})[0] == "no_edge"
    # coach's player has no record but a good option existed: no win-chance claim
    verdict, pick, coach, gap = judge("Z", ranked, {"A", "Z"})
    assert verdict == "no_read" and pick == "A" and np.isnan(gap)
    assert judge("Z", pd.Series(dtype=float), {"Z"})[0] == "no_read"
    assert EDGE == 0.5


def test_rank_leaves_the_replayed_game_out():
    rows = []
    for g in range(6):
        for player, excess in (("Hot", 3.0), ("Cold", -3.0)):
            rows.append({"team": "T", "player": player, "game_id": f"g{g}", "phase": "Q4 late",
                         "margin_band": "Within 5", "opponent_starter_band": "3–5 starters",
                         "minutes": 6.0, "leverage": 1.0, "excess_adj": excess, "baseline_games": 10})
    # the replayed game is the only one where "Cold" was great: it must not count
    rows.append({**rows[1], "game_id": "replayed", "excess_adj": 500.0})
    moments = pd.DataFrame(rows)
    ranked, scope = rank(moments, "T", "replayed", ["Q4 late"], "Within 5", "3–5 starters")
    assert scope == "exact" and list(ranked.index) == ["Hot", "Cold"]
    assert ranked["Hot"] > 0 > ranked["Cold"]
    with_game, _ = rank(moments, "T", "other", ["Q4 late"], "Within 5", "3–5 starters")
    assert with_game["Cold"] > ranked["Cold"]


def test_drama_counts_lead_changes_and_overtime():
    t = pd.DataFrame({"elapsed": [0, 100, 2200, 2500, 2900], "away_score": [0, 2, 50, 52, 60],
                      "home_score": [0, 0, 51, 51, 61], "wp_home": [.5, .45, .6, .4, 1.0]})
    d = drama(t)
    assert d["lead_changes"] == 3 and d["overtime"] and d["final_margin"] == 1
    assert d["late_swing"] == pytest.approx(0.2)


def test_clocks():
    assert clock(0) == "Q1 12:00" and clock(720) == "Q1 0:00" and clock(2735) == "Q4 2:25"
    assert clock(2880 + 252) == "OT 0:48" and clock(2880 + 300 + 1) == "OT2 4:59"
    assert period_clock(4, 720) == "Q4 12:00" and period_clock(6, 30) == "OT2 0:30"


def test_wp_at_holds_until_next_score():
    tl = pd.DataFrame({"elapsed": [0, 10, 30], "wp_home": [.5, .6, .4], "away_score": [0, 0, 2],
                       "home_score": [0, 2, 2]})
    assert wp_at(tl, 25).wp_home == .6 and wp_at(tl, 30).wp_home == .4 and wp_at(tl, 0).wp_home == .5


def test_committed_replay_data_is_consistent():
    games = pd.read_csv(REPLAY / "games.csv", dtype={"game_id": str})
    tl = pd.read_csv(REPLAY / "timeline.csv.gz", dtype={"game_id": str})
    subs = pd.read_csv(REPLAY / "subs.csv", dtype={"game_id": str})
    assert len(games) == 40 and games.final_margin.le(5).all()
    assert set(tl.game_id) == set(games.game_id) and set(subs.game_id) <= set(games.game_id)
    final = tl.sort_values("elapsed", kind="stable").groupby("game_id").tail(1).set_index("game_id")
    g = games.set_index("game_id").reindex(final.index)
    assert (final.home_score == g.home_score).all() and (final.away_score == g.away_score).all()
    assert final.wp_home.isin([0.0, 1.0]).all() and tl.wp_home.between(0, 1).all()
    assert subs.verdict.isin(["match", "ours", "no_edge", "no_read"]).all()
    ours = subs[subs.verdict == "ours"]
    assert ours.wp_diff.ge(0).all() and ours.gap_per_12.ge(EDGE).all()
    assert (ours.our_pick != ours.player_in).all() and (ours.our_pick != ours.player_out).all()
    assert subs[subs.verdict != "ours"].wp_diff.fillna(0).eq(0).all()
    assert subs.reason.ne("garbage_time").all()


def test_replay_tab_plays_and_jumps():
    app = AppTest.from_file(str(REPO / "app.py"), default_timeout=120).run()
    assert not app.exception
    assert any("Replay a game: would our tool have made the same calls?" in m.value for m in app.markdown)
    assert any('class="sb"' in m.value for m in app.markdown)  # scoreboard
    app.button(key="rp_big").click().run()
    assert not app.exception
    assert any('class="call now"' in m.value for m in app.markdown)  # the jumped-to call is highlighted
    app.button(key="rp_back").click().run()
    app.button(key="rp_fwd").click().run()
    assert not app.exception
    app.button(key="rp_q_Q2").click().run()
    assert not app.exception
    assert any('class="qcard"' in m.value for m in app.markdown)  # played quarters summarised
    assert any("Not played yet" in m.value for m in app.markdown)  # quarters after the playhead stay hidden
    assert any("Last 3 minutes" in m.value for m in app.markdown)
    other = pd.read_csv(REPLAY / "games.csv", dtype={"game_id": str}).game_id.iloc[3]
    app.selectbox(key="rp_game").set_value(other).run()
    assert not app.exception
    app.toggle(key="rp_only").set_value(True).run()
    assert not app.exception


def test_periods_and_steps():
    assert [p[0] for p in periods(2880)] == ["Q1", "Q2", "Q3", "Q4"]
    assert [p[0] for p in periods(2880 + 600)] == ["Q1", "Q2", "Q3", "Q4", "OT", "OT2"]
    pts = [0, 100, 170, 400, 900]
    assert step_index(pts, 0, 180) == 2 and step_index(pts, 2, 180) == 3
    assert step_index(pts, 4, 180) == 4 and step_index(pts, 1, -180) == 0
    assert step_index(pts, 3, 1) == 4  # always moves at least one step


def test_interval_summary_from_either_side():
    tl = pd.DataFrame({"elapsed": [0, 300, 720], "away_score": [0, 10, 20], "home_score": [0, 12, 30],
                       "wp_home": [.5, .55, .7]})
    calls = pd.DataFrame({"elapsed": [200, 500, 800], "verdict": ["ours", "match", "ours"],
                          "wp_diff": [.01, float("nan"), .02]})
    g = pd.Series({"home_team": "H", "away_team": "A"})
    h = interval_summary(tl, calls, 0, 720, "H", g)
    assert (h["own"], h["opp"], h["calls"], h["ours"], h["match"]) == (30, 20, 2, 1, 1)
    assert h["wp_end"] - h["wp_start"] == pytest.approx(.2) and h["gain"] == pytest.approx(.01)
    a = interval_summary(tl, calls, 300, 720, "A", g)
    assert (a["own"], a["opp"], a["calls"]) == (10, 18, 1)
    assert a["wp_end"] - a["wp_start"] == pytest.approx(-.15)
