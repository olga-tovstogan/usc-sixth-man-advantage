"""Explicitly synthetic unit fixtures; never used as dashboard/demo results."""

import json
import pandas as pd
import pytest

from src.cleaning import clean_events, clock_seconds
from src.loading import season_path
from src.reconstruction import reconstruct_segments
from src.validation import validate_events


def fixture_game():
    """Four complete, synthetic periods with substitutions between same-clock free throws."""
    rows = []
    base = {"game_id": "1", "data_set": "test-only", "date": "2025-10-21",
            **{f"a{i}": f"A{i}" for i in range(1, 6)}, **{f"h{i}": f"H{i}" for i in range(1, 6)},
            "away_score": "0", "home_score": "0", "team": "", "entered": "", "left": "",
            "player": "", "points": "", "away_team": "AAA", "home_team": "HHH"}

    def add(period, clock, event, **changes):
        base.update(changes)
        row = dict(base, period=str(period), remaining_time=clock, event_type=event, play_id=str(len(rows) * 10))
        rows.append(row)
        for key in ["entered", "left", "points", "player", "team"]:
            base[key] = ""

    add(1, "0:12:00", "start of period")
    add(1, "0:06:00", "free throw", away_score="1", points="1", team="AAA")
    add(1, "0:06:00", "substitution", a5="", left="A5", team="AAA")
    add(1, "0:06:00", "substitution", a5="BENCH", entered="BENCH", team="AAA")
    add(1, "0:06:00", "free throw", away_score="2", points="1", team="AAA")
    add(1, "0:00:00", "end of period")
    for period in range(2, 5):
        add(period, "0:12:00", "start of period")
        add(period, "0:00:00", "end of period")
    add(4, "0:00:00", "end of game")
    return pd.DataFrame(rows)


def test_same_clock_free_throws_are_attributed_to_correct_lineups():
    frame = clean_events(fixture_game())
    coverage, validation, issues = validate_events(frame, "2025-2026")
    assert coverage["internally_complete"] and issues.empty
    segments, audit = reconstruct_segments(frame)
    away = segments.loc[~segments.is_home]
    q1 = away.loc[away.period.eq(1)]
    assert q1.points_for.tolist() == [1, 1]
    assert q1.duration_seconds.tolist() == [360, 360]
    assert json.loads(q1.iloc[0].bench_players) == []
    assert json.loads(q1.iloc[1].bench_players) == ["BENCH"]
    assert q1.entry_margin.tolist() == [0, 1]
    assert audit.conserved.all()
    assert away.duration_seconds.sum() == 2880


@pytest.mark.parametrize("value,expected", [("0:12:00", 720), ("05:00", 300), ("0:00:00", 0)])
def test_clock_parser(value, expected):
    assert clock_seconds(value) == expected


@pytest.mark.parametrize("value", ["0:12:60", "12:3", "oops", "-1:30", ""])
def test_malformed_clocks(value):
    assert pd.isna(clock_seconds(value))


def test_required_columns_and_id_collision_fail_closed():
    raw = fixture_game()
    with pytest.raises(ValueError, match="Missing required"):
        clean_events(raw.drop(columns="period"))
    raw.loc[1, "game_id"] = "0000000001"
    with pytest.raises(ValueError, match="merge distinct"):
        clean_events(raw)


def test_repeated_play_id_is_retained_and_source_order_is_unique():
    raw = fixture_game()
    raw.loc[4, "play_id"] = raw.loc[3, "play_id"]
    frame = clean_events(raw)
    _, report, issues = validate_events(frame)
    assert issues.empty
    assert report["warnings"]["repeated_game_play_keys_retained"] == 1
    assert len(frame) == len(raw) and frame.source_row.is_unique


@pytest.mark.parametrize("mutation,code", [
    (lambda d: d.__setitem__("remaining_time", d.remaining_time.mask(d.index == 4, "0:06:01")), "clock_reversal"),
    (lambda d: d.__setitem__("a5", d.a5.mask(d.index == 4, "A1")), "invalid_lineup_snapshot"),
    (lambda d: d.__setitem__("left", d.left.mask(d.index == 2, "NOT_ON_COURT")), "substitution_exit_not_on_court"),
    (lambda d: d.__setitem__("away_score", d.away_score.mask(d.index == 4, "0")), "inconsistent_score_delta"),
])
def test_ambiguous_games_are_quarantined(mutation, code):
    raw = fixture_game()
    mutation(raw)
    _, report, issues = validate_events(clean_events(raw))
    assert code in set(issues.code)
    assert report["games_quarantined"] == 1


def test_invalid_snapshot_cannot_bridge_elapsed_time():
    raw = fixture_game()
    raw.loc[3, "remaining_time"] = "0:05:59"
    _, _, issues = validate_events(clean_events(raw))
    assert "time_during_incomplete_substitution" in set(issues.code)


def test_zero_duration_scoring_is_preserved_in_its_own_lineup():
    raw = fixture_game()
    exit_row = raw.iloc[4].to_dict()
    exit_row.update(event_type="substitution", a5="", left="BENCH", entered="", points="", play_id="41")
    entry_row = dict(exit_row, a5="BENCH2", left="", entered="BENCH2", play_id="42")
    tail = raw.iloc[5:].copy()
    tail["a5"] = "BENCH2"
    raw = pd.concat([raw.iloc[:5], pd.DataFrame([exit_row, entry_row]), tail], ignore_index=True)
    frame = clean_events(raw)
    _, _, issues = validate_events(frame)
    assert issues.empty
    segments, audit = reconstruct_segments(frame)
    q1 = segments.loc[~segments.is_home & segments.period.eq(1)]
    assert q1.duration_seconds.tolist() == [360, 0, 360]
    assert q1.points_for.tolist() == [1, 1, 0]
    assert json.loads(q1.iloc[1].bench_players) == ["BENCH"]
    assert audit.conserved.all()


@pytest.mark.parametrize("column,value,code", [("date", "bad date", "malformed_required_value"),
    ("game_id", "", "invalid_game_id"), ("points", "bad points", "malformed_points")])
def test_missing_or_malformed_required_records_are_reported(column, value, code):
    raw = fixture_game()
    raw.loc[1, column] = value
    _, _, issues = validate_events(clean_events(raw))
    assert code in set(issues.code)


def test_legacy_team_adapter_requires_unambiguous_supplied_roster_evidence():
    raw = fixture_game().drop(columns=["away_team", "home_team"])
    raw.loc[1, ["player", "team"]] = ["A1", "AAA"]
    raw.loc[5, ["player", "team"]] = ["H1", "HHH"]
    frame = clean_events(raw)
    assert set(frame.away_team) == {"AAA"}
    assert set(frame.home_team) == {"HHH"}


def test_season_path_rejects_unsafe_or_nonconsecutive_seasons():
    with pytest.raises(ValueError):
        season_path("../2025-2026")
    with pytest.raises(ValueError):
        season_path("2025-2027")


def test_period_opening_substitutions_before_complete_lineup():
    """Source logs between-period substitutions before the new period's start row."""
    raw = fixture_game()
    q2 = raw.index[(raw.period == "2") & (raw.event_type == "start of period")][0]
    exit_row = raw.loc[q2].copy()
    exit_row.update({"event_type": "substitution", "a5": "", "left": "BENCH", "team": "AAA"})
    entry_row = raw.loc[q2].copy()
    entry_row.update({"event_type": "substitution", "a5": "A5", "entered": "A5", "team": "AAA"})
    raw.loc[q2, "a5"] = "A5"
    later = raw.index > q2
    raw.loc[later, "a5"] = "A5"
    raw = pd.concat([raw.loc[:q2 - 1], pd.DataFrame([exit_row, entry_row]), raw.loc[q2:]],
                    ignore_index=True)
    frame = clean_events(raw)
    _, _, issues = validate_events(frame, "2025-2026")
    assert issues.empty
    segments, audit = reconstruct_segments(frame)
    away = segments.loc[~segments.is_home]
    q2_segments = away.loc[away.period.eq(2)]
    assert q2_segments.duration_seconds.tolist() == [720]
    assert json.loads(q2_segments.iloc[0].lineup) == ["A1", "A2", "A3", "A4", "A5"]
    assert audit.conserved.all() and away.duration_seconds.sum() == 2880


def _batch_stamped_with_final_lineup(final_a5="BENCH"):
    """Same-clock exit then entry, both rows already showing the post-batch lineup."""
    raw = fixture_game()
    raw.loc[2, "a5"] = final_a5
    return raw


def test_substitution_batch_with_final_lineup_on_every_row_is_accepted():
    raw = _batch_stamped_with_final_lineup()
    frame = clean_events(raw)
    _, report, issues = validate_events(frame)
    assert issues.empty and report["games_quarantined"] == 0
    segments, audit = reconstruct_segments(frame)
    q1 = segments.loc[~segments.is_home & segments.period.eq(1)]
    assert q1.points_for.tolist() == [1, 1] and audit.conserved.all()


def test_substitution_batch_that_does_not_explain_lineup_is_quarantined():
    raw = _batch_stamped_with_final_lineup()
    raw.loc[3:, "a5"] = raw.loc[3:, "a5"].where(raw.loc[3:, "period"] != "1", "SOMEONE_ELSE")
    _, _, issues = validate_events(clean_events(raw))
    assert "substitution_snapshot_disagreement" in set(issues.code)


def test_legacy_sub_rows_keep_previous_snapshot():
    """Pre-2025-26 files stamp the incoming player on the type=sub row; the snapshot must lag to the next row."""
    import pandas as pd
    from src.cleaning import clean_events, LINEUP_A, LINEUP_H
    base = {c: "" for c in ["game_id", "data_set", "date", "period", "away_score", "home_score", "remaining_time",
                            "play_id", "team", "event_type", "type", "entered", "left", "player", "points"]}
    old = dict(zip(LINEUP_A + LINEUP_H, [f"A{i}" for i in range(5)] + [f"H{i}" for i in range(5)]))
    new = {**old, "a1": "A9"}
    rows = [dict(base, **old, event_type="foul", team="AAA", player="A1"),
            dict(base, **new, event_type="substitution", type="sub", team="AAA", entered="A9", left="A1"),
            dict(base, **new, event_type="shot", team="AAA", player="A9")]
    for r in rows:
        r.update(game_id="1", data_set="x", date="2024-10-22", period="1", away_score="0", home_score="0",
                 remaining_time="0:11:00", play_id="1", points="")
    f = clean_events(pd.DataFrame(rows))
    assert f.legacy.all() and f.a1.tolist() == ["A0", "A0", "A9"]
