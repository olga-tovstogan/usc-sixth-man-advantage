"""Small synthetic calculation fixtures; none are displayed as competition data."""

import json
import math

import pandas as pd
import pytest

from src.metrics import add_context, score_segments, summarize


def segment(identifier, game, minutes, points, *, player_on=False, bench=True, **changes):
    row = {
        "segment_id": identifier, "game_id": game, "team": "TEST", "data_set": "TEST season",
        "period": 2, "start_remaining_seconds": 600, "duration_seconds": minutes * 60,
        "entry_margin": 0, "net_points": points, "opponent_starters": 4,
        "lineup": json.dumps(["Reserve", "A", "B", "C", "D"] if player_on else ["A", "B", "C", "D", "E"]),
        "bench_players": json.dumps(["Reserve"] if player_on and bench else []),
    }
    row.update(changes)
    return row


def matched_fixture():
    return pd.DataFrame([
        segment("a-on", "A", 6, 6, player_on=True),
        segment("a-off", "A", 5, 100),  # Same-game scoring must never enter its baseline.
        segment("b-off", "B", 4, 0),
        segment("c-off", "C", 4, 4),
        segment("d-off", "D", 4, -4),
    ])


def test_exact_other_game_off_court_baseline_and_shrinkage():
    scored = score_segments(matched_fixture())
    assert len(scored) == 1
    row = scored.iloc[0]
    assert bool(row.matched)
    assert row.baseline_minutes == pytest.approx(12)
    assert row.baseline_games == 3
    assert row.baseline_rate == pytest.approx(0)
    assert row.excess_points == pytest.approx(6)
    result = summarize(scored, prior_minutes=60, min_minutes=0, min_games=1).iloc[0]
    assert result.raw_lift == pytest.approx(12)
    assert result.lift == pytest.approx(12 * 6 / 66)
    assert result.coverage == 1
    assert math.isnan(result.lower)  # One game cannot show across-game variation.
    assert bool(result.eligible)


def test_baseline_excludes_on_court_time_even_when_player_starts_another_game():
    rows = matched_fixture().to_dict("records")
    rows.append(segment("b-on", "B", 2, 50, player_on=True, bench=False))
    scored = score_segments(pd.DataFrame(rows))
    assert len(scored) == 1  # Starter's exposure is not a bench opportunity.
    assert scored.iloc[0].baseline_rate == pytest.approx(0)
    assert scored.iloc[0].baseline_minutes == pytest.approx(12)
    assert scored.iloc[0].baseline_games == 3


def test_baseline_game_count_excludes_games_with_player_on_for_entire_cell():
    rows = matched_fixture().to_dict("records")
    rows.append(segment("e-on", "E", 5, 40, player_on=True, bench=False))
    scored = score_segments(pd.DataFrame(rows))
    assert scored.iloc[0].baseline_games == 3
    assert scored.iloc[0].baseline_minutes == pytest.approx(12)


def test_strict_baseline_thresholds_no_silent_fallback():
    frame = matched_fixture()
    frame.loc[frame.game_id.eq("D"), "entry_margin"] = 6
    scored = score_segments(frame)
    assert not bool(scored.iloc[0].matched)
    assert scored.iloc[0].baseline_games == 2
    result = summarize(scored).iloc[0]
    assert math.isnan(result.lift)
    assert math.isnan(result.raw_lift)
    assert result.matched_minutes == 0
    assert result.total_minutes == 6
    assert result.coverage == 0
    assert not bool(result.eligible)
    # Three games alone do not meet the ten-minute exposure threshold.
    frame = matched_fixture()
    frame.loc[frame.game_id.ne("A"), "duration_seconds"] = 180
    assert not bool(score_segments(frame).iloc[0].matched)


@pytest.mark.parametrize("column,value", [
    ("team", "OTHER"), ("data_set", "OTHER stage"), ("period", 3),
    ("entry_margin", -6), ("opponent_starters", 2),
])
def test_matching_requires_each_context_dimension(column, value):
    frame = matched_fixture()
    frame.loc[frame.game_id.eq("D"), column] = value
    assert not bool(score_segments(frame).iloc[0].matched)


def test_context_boundary_definitions():
    rows = [segment(str(i), "A", 1, 0, entry_margin=margin, period=4,
                    start_remaining_seconds=clock, opponent_starters=starters)
            for i, (margin, clock, starters) in enumerate([
                (-16, 361, 2), (-15, 360, 3), (-6, 300, 0), (-5, 120, 5),
                (5, 60, 4), (6, 10, 1), (15, 9, 2), (16, 0, 3)])]
    result = add_context(pd.DataFrame(rows))
    assert result.margin_band.tolist() == [
        "Trailing 16+", "Trailing 6–15", "Trailing 6–15", "Within 5",
        "Within 5", "Leading 6–15", "Leading 6–15", "Leading 16+",
    ]
    assert result.phase.iloc[0] == "Q4 early"
    assert result.phase.iloc[1] == "Q4 late"
    assert result.opponent_starter_band.iloc[0] == "0–2 starters"
    assert result.opponent_starter_band.iloc[1] == "3–5 starters"
    overtime = add_context(pd.DataFrame([segment("ot", "A", 1, 0, period=5, start_remaining_seconds=300)]))
    assert overtime.phase.iloc[0] == "OT"


def test_exposure_weighted_calculation_not_mean_of_segment_rates():
    frame = matched_fixture().loc[lambda data: ~data.segment_id.eq("a-on")]
    frame = pd.concat([frame, pd.DataFrame([
        segment("a1", "A", 1, 2, player_on=True),
        segment("a2", "A", 9, 0, player_on=True),
    ])], ignore_index=True)
    result = summarize(score_segments(frame), prior_minutes=60, min_minutes=0, min_games=1).iloc[0]
    assert result.raw_lift == pytest.approx(12 * 2 / 10)
    assert result.lift == pytest.approx(12 * 2 / 70)
    assert result.segments == 2
    assert result.games == 1


def test_zero_duration_points_not_in_metric_or_benchmark():
    rows = matched_fixture().to_dict("records")
    rows.extend([
        segment("zero-off", "B", 0, 100),
        segment("zero-on", "A", 0, 100, player_on=True),
    ])
    scored = score_segments(pd.DataFrame(rows))
    assert len(scored) == 1
    assert scored.iloc[0].baseline_rate == 0
    assert scored.iloc[0].excess_points == 6


def test_coverage_uses_all_selected_exposure_and_filters_do_not_refit_baseline():
    rows = matched_fixture().to_dict("records")
    rows.append(segment("a-unmatched", "A", 6, 20, player_on=True, entry_margin=20))
    scored = score_segments(pd.DataFrame(rows))
    result = summarize(scored, min_minutes=0, min_games=1).iloc[0]
    assert result.total_minutes == 12
    assert result.matched_minutes == 6
    assert result.coverage == 0.5
    filtered = scored.loc[scored.margin_band.eq("Within 5")]
    assert summarize(filtered, min_minutes=0, min_games=1).iloc[0].coverage == 1
    assert filtered.iloc[0].baseline_minutes == 12


def test_game_cluster_interval_reproducible_and_prior_sensitivity():
    rows = matched_fixture().to_dict("records")
    rows.extend([
        segment("e-on", "E", 6, -3, player_on=True),
        segment("f-on", "F", 6, 9, player_on=True),
    ])
    scored = score_segments(pd.DataFrame(rows))
    first = summarize(scored, prior_minutes=60, min_minutes=0, min_games=1)
    second = summarize(scored.sample(frac=1, random_state=21), prior_minutes=60, min_minutes=0, min_games=1)
    pd.testing.assert_frame_equal(first, second)
    assert first.iloc[0].lower < first.iloc[0].upper
    assert first.iloc[0].games == 3
    zero = summarize(scored, prior_minutes=0, min_minutes=0, min_games=1).iloc[0]
    assert zero.lift == zero.raw_lift
    conservative = summarize(scored, prior_minutes=120, min_minutes=0, min_games=1).iloc[0]
    assert abs(conservative.lift) < abs(first.iloc[0].lift) < abs(zero.lift)


def test_empty_and_no_bench_inputs_have_stable_schema():
    empty = score_segments(matched_fixture().iloc[0:0])
    assert empty.empty
    assert pd.api.types.is_bool_dtype(empty.matched)
    assert summarize(empty).empty
    no_bench = matched_fixture().copy()
    no_bench["bench_players"] = "[]"
    assert score_segments(no_bench).empty


@pytest.mark.parametrize("change", [
    {"duration_seconds": -1}, {"entry_margin": float("nan")},
    {"opponent_starters": 6}, {"period": 0}, {"start_remaining_seconds": 721},
    {"lineup": '["A","A","B","C","D"]'}, {"lineup": "not JSON"},
    {"bench_players": '["Absent"]'},
])
def test_malformed_contract_fails_closed(change):
    frame = matched_fixture()
    for key, value in change.items():
        frame.loc[0, key] = value
    with pytest.raises(ValueError):
        score_segments(frame)


def test_duplicate_segment_and_missing_column_are_rejected():
    frame = matched_fixture()
    with pytest.raises(ValueError, match="unique"):
        score_segments(pd.concat([frame, frame.iloc[:1]], ignore_index=True))
    with pytest.raises(ValueError, match="Missing metric columns"):
        score_segments(frame.drop(columns="entry_margin"))


def test_summary_rejects_string_boolean_and_invalid_tuning_parameters():
    scored = score_segments(matched_fixture())
    scored["matched"] = "False"
    with pytest.raises(ValueError, match="boolean"):
        summarize(scored)
    with pytest.raises(ValueError):
        score_segments(matched_fixture(), min_baseline_games=0)
    with pytest.raises(ValueError):
        summarize(pd.DataFrame(), prior_minutes=-1)


def test_vectorized_benchmark_matches_independent_direct_row_selection():
    rows = []
    for game_number in range(8):
        for context_number, margin in enumerate([0, 12]):
            for rotation in range(3):
                rows.append(segment(
                    f"g{game_number}-c{context_number}-r{rotation}", f"G{game_number}",
                    1 + (game_number + rotation) % 4,
                    ((game_number * 3 + rotation) % 9) - 4,
                    player_on=(game_number + rotation) % 3 != 0,
                    bench=game_number % 4 != 0,
                    entry_margin=margin,
                ))
    frame = pd.DataFrame(rows)
    context = add_context(frame)
    scored = score_segments(frame)
    for row in scored.itertuples(index=False):
        comparison = context.loc[
            context.game_id.ne(row.game_id)
            & context.team.eq(row.team)
            & context.data_set.eq(row.data_set)
            & context.phase.eq(row.phase)
            & context.margin_band.eq(row.margin_band)
            & context.opponent_starter_band.eq(row.opponent_starter_band)
            & context.lineup.map(lambda names: row.player not in json.loads(names))
        ]
        assert row.baseline_minutes == pytest.approx(comparison.minutes.sum())
        assert row.baseline_games == comparison.game_id.nunique()
        supported = comparison.minutes.sum() >= 10 and comparison.game_id.nunique() >= 3
        assert row.matched == supported
        if supported:
            baseline = comparison.net_points.sum() / comparison.minutes.sum()
            assert row.baseline_rate == pytest.approx(baseline)
            assert row.excess_points == pytest.approx(row.net_points - baseline * row.minutes)


def test_leverage_lift_weights_excess_points_by_segment_leverage():
    frame = matched_fixture()
    frame = pd.concat([frame, pd.DataFrame([segment("e-on", "E", 6, -6, player_on=True)])],
                      ignore_index=True)
    frame["leverage"] = [3.0, 1.0, 1.0, 1.0, 1.0, 1.0]
    scored = score_segments(frame)
    # e-on baseline: other games A-D off court = (100 + 0 + 4 - 4) / 17 minutes.
    excess = scored.set_index("segment_id")["excess_points"]
    result = summarize(scored, prior_minutes=0, min_minutes=0, min_games=1,
                       bootstrap_repetitions=0).iloc[0]
    assert result.avg_leverage == pytest.approx((3 * 6 + 1 * 6) / 12)
    assert result.leverage_lift == pytest.approx(
        12 * (3 * excess["a-on"] + excess["e-on"]) / (3 * 6 + 6))
    assert result.lift == pytest.approx(12 * (excess["a-on"] + excess["e-on"]) / 12)


def test_summary_without_leverage_column_reports_unavailable_not_zero():
    result = summarize(score_segments(matched_fixture()), min_minutes=0, min_games=1).iloc[0]
    assert math.isnan(result.leverage_lift) and math.isnan(result.avg_leverage)


def test_zero_leverage_exposure_without_prior_is_unavailable_not_an_error():
    frame = matched_fixture()
    frame["leverage"] = 0.0
    result = summarize(score_segments(frame), prior_minutes=0, min_minutes=0, min_games=1).iloc[0]
    assert result.avg_leverage == 0
    assert math.isnan(result.leverage_lift)


def test_default_prior_is_the_reliability_selected_value():
    from src.metrics import DEFAULT_PRIOR_MINUTES
    result = summarize(score_segments(matched_fixture()), min_minutes=0, min_games=1).iloc[0]
    assert result.prior_minutes == DEFAULT_PRIOR_MINUTES == 480
