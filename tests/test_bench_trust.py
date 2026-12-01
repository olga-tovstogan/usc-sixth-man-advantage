"""Smoke test: the deployed entry point opens the Bench trust page without errors (uses committed deploy/ data)."""

from pathlib import Path

from streamlit.testing.v1 import AppTest

ENTRY = Path(__file__).resolve().parents[1] / "streamlit_app.py"


def test_bench_trust_opens_and_handles_a_team():
    app = AppTest.from_file(str(ENTRY), default_timeout=120).run()
    assert not app.exception
    assert any("The Bench Trust Gap" in m.value for m in app.markdown)
    app.selectbox[0].set_value("DEN").run()
    assert not app.exception
    assert any('class="kpis"' in m.value for m in app.markdown)  # team headline: wins lost to the trust gap
    assert any('class="answer"' in m.value for m in app.markdown)
    app.slider[0].set_value(2.0).run()
    app.slider[1].set_value(-2).run()
    assert not app.exception
