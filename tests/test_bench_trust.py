"""Smoke test: the deployed entry point opens the Bench trust page without errors (uses committed deploy/ data)."""

from pathlib import Path

from streamlit.testing.v1 import AppTest

ENTRY = Path(__file__).resolve().parents[1] / "streamlit_app.py"


def test_bench_trust_opens_and_handles_a_team():
    app = AppTest.from_file(str(ENTRY), default_timeout=120).run()
    assert not app.exception
    assert app.title[0].value == "Which substitute should the coach send in?"
    app.selectbox[0].set_value("DEN").run()
    assert not app.exception
