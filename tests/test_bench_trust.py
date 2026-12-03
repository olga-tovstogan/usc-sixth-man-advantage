"""Smoke test: the deployed entry point opens the Bench trust page without errors (uses committed deploy/ data)."""

import re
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
    assert any("Late-game call sheet" in m.value for m in app.markdown)  # pregame card
    more = next(e for e in app.expander if e.label.startswith("More:"))  # side questions folded into one place
    assert any("Runs and timeouts" in m.value for m in more.markdown)
    assert any("What foul trouble costs you" in m.value for m in more.markdown)
    # Pregame picks clear the live tab's 0.5 bar: no coin flips on the card.
    sheet = next(m.value for m in app.markdown if "Up big (" in m.value)
    assert all(float(v) >= 0.5 for v in re.findall(r"([+-]\d+\.\d) per quarter", sheet))
    assert not any("Every option in this spot" in e.label for e in app.expander)
    app.radio[0].set_value("Last 15 games").run()
    assert not app.exception
    app.slider[0].set_value(2.0).run()
    app.slider[1].set_value(-2).run()
    assert not app.exception


def test_game_card_names_each_opponent_lineup():
    app = AppTest.from_file(str(ENTRY), default_timeout=120).run()
    box = next(s for s in app.selectbox if s.label == "Their lineup on the floor")
    for choice in box.options:
        box.set_value(choice).run()
        assert not app.exception, choice
        box = next(s for s in app.selectbox if s.label == "Their lineup on the floor")
    assert any("vs. their bench" in m.value for m in app.markdown)
