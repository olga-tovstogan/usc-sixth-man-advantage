"""UI behavior using explicitly synthetic fixtures, never dashboard demo data."""

import json
from pathlib import Path

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest


APP = Path(__file__).resolve().parents[1] / "coach_tool.py"


@pytest.fixture
def test_processed(tmp_path, monkeypatch):
    monkeypatch.setenv("USC_PROCESSED_ROOT", str(tmp_path))
    monkeypatch.setenv("USC_SEASON", "2025-2026")
    season = tmp_path / "2025-2026"
    season.mkdir()
    rows = []
    for game in range(20):
        for on_court in (False, True):
            rows.append({
                "segment_id": f"test-{game}-{on_court}", "game_id": f"{game:010d}",
                "date": "2025-11-01", "data_set": "TEST Regular Season", "team": "TEST",
                "opponent": "OPP", "period": 2, "start_remaining_seconds": 600,
                "duration_seconds": 120, "entry_margin": 0, "net_points": int(on_court),
                "lineup": json.dumps(["Reserve A", "Reserve B", "A", "B", "C"] if on_court else ["A", "B", "C", "D", "E"]),
                "opponent_lineup": json.dumps(["V", "W", "X", "Y", "Z"]),
                "bench_players": json.dumps(["Reserve A", "Reserve B"] if on_court else []),
                "opponent_starters": 4, "action_count": 8,
                "source_start_row": game * 2 + 1, "source_end_row": game * 2 + 2,
            })
    pd.DataFrame(rows).to_csv(season / "segments.csv", index=False)
    (season / "run.json").write_text(json.dumps({"season": "2025-2026", "outputs_complete": True}))
    (season / "coverage.json").write_text(json.dumps({"games": 20, "date_min": "2025-11-01", "date_max": "2025-11-01"}))
    (season / "validation.json").write_text(json.dumps({"games_accepted": 20, "games_quarantined": 0}))
    return season


def test_missing_processed_data_shows_pipeline_command(tmp_path, monkeypatch):
    monkeypatch.setenv("USC_PROCESSED_ROOT", str(tmp_path))
    monkeypatch.setenv("USC_SEASON", "2025-2026")
    app = AppTest.from_file(str(APP)).run(timeout=30)
    assert not app.exception
    assert any("No processed competition data" in notice.value for notice in app.info)
    assert "src.pipeline --season 2025-2026" in app.code[0].value
    assert len(app.metric) == 0


def test_invalid_season_is_rejected(monkeypatch):
    monkeypatch.setenv("USC_SEASON", "../../unexpected")
    app = AppTest.from_file(str(APP)).run(timeout=30)
    assert not app.exception
    assert "Invalid USC_SEASON" in app.error[0].value


def test_malformed_processed_file_shows_error(tmp_path, monkeypatch):
    monkeypatch.setenv("USC_PROCESSED_ROOT", str(tmp_path))
    monkeypatch.setenv("USC_SEASON", "2025-2026")
    season = tmp_path / "2025-2026"
    season.mkdir()
    (season / "segments.csv").write_text("unexpected\nvalue\n")
    (season / "run.json").write_text(json.dumps({"season": "2025-2026", "outputs_complete": True}))
    app = AppTest.from_file(str(APP)).run(timeout=30)
    assert not app.exception
    assert "missing columns" in app.error[0].value
    assert len(app.metric) == 0


def test_incomplete_run_never_displays_stale_results(test_processed):
    (test_processed / "run.json").write_text(json.dumps({"season": "2025-2026", "outputs_complete": False}))
    app = AppTest.from_file(str(APP)).run(timeout=30)
    assert not app.exception
    assert "no successfully completed pipeline run" in app.error[0].value
    assert len(app.metric) == 0


def test_dashboard_filters_thresholds_and_prior(test_processed):
    app = AppTest.from_file(str(APP)).run(timeout=45)
    assert not app.exception
    assert app.metric[0].value == "2"
    assert app.metric[1].value == "100%"
    assert app.metric[2].value == "20"
    assert app.selectbox(key="prior").value == 480
    default_lift = float(app.dataframe[0].value.iloc[0]["lift"])
    assert default_lift == pytest.approx(12 * 20 / (40 + 480))

    app.selectbox(key="prior").set_value(0).run(timeout=45)
    assert not app.exception
    assert float(app.dataframe[0].value.iloc[0]["lift"]) == pytest.approx(6)

    app.number_input(key="min_minutes").set_value(100).run(timeout=45)
    assert not app.exception
    assert app.metric[0].value == "0"
    assert any("No reserve meets" in warning.value for warning in app.warning)

    app.multiselect(key="phase").set_value([]).run(timeout=45)
    assert not app.exception
    assert any("No reserve segments match" in notice.value for notice in app.info)
    assert len(app.metric) == 0


def test_optional_game_filter_changes_exposure_not_benchmarks(test_processed):
    app = AppTest.from_file(str(APP)).run(timeout=45)
    app.multiselect(key="games").set_value(["0000000000"]).run(timeout=45)
    assert not app.exception
    table = app.dataframe[0].value
    assert table["total_games"].eq(1).all()
    assert table["matched_minutes"].eq(2).all()
    assert table["coverage"].eq(1).all()
    assert table["lift"].eq(12 / (2 + 480)).all()
