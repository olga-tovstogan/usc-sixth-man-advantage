# Sixth Man Advantage: Bench trust

USC Sports Data Analytics Case Competition, November 2026 (MSBA round 1).

**The question:** when a game is close, are coaches trusting the right substitutes?

**The idea: the Bench Trust Gap.** The gap between who coaches trust in close games and who actually helps their team. Across the league, trust barely tracks help, and a measure built only on first-half games picks better close-game substitutes for the rest of the season than the coaches did.

**The one number:** for every substitute, how much better (or worse) their team does with them on the court than the same team does in the same kind of moment without them, in points per 12 minutes. "Same kind of moment" means the same score gap, time left and opponent lineup, taken from other games. Each minute counts by how much it could swing the result (win-probability leverage), the result is adjusted for opponent strength, and small samples are pulled toward zero. We then compare that number with how often the coach actually uses the player in close-game moments.

The dashboard has two tabs that use this same number:

- **During the Game** (for the coach): pick when in the game, the score and the opponent's lineup, and get one sentence on which substitute to send in, with a "solid" or "thin" evidence tag.
- **After the Season** (for the general manager): a league map of impact vs. trust, with "play more" and "rethink" corners, the team's verdict, wins left on the bench, a what-if slider for moving close-game minutes, and a player drill-down.

A pop-up explains the page (**How to use this dashboard**). The evidence (data checks, method, uncertainty, backtest, cross-season checks, limits) is in `docs/how_we_know_it_holds_up.md`; it was removed from the app on 2026-12-01.

## Data: 2025-26 only

We use only the play-by-play supplied by the organizers. The supplied archive contains 24 seasons (2002-03 to 2025-26). The organizers' corrected prompt (2026-11-30) allows all supplied seasons. **Every number on the dashboard, including the win-probability model, comes from 2025-26**; 2023-24 and 2024-25 are rebuilt only for the cross-season check, and 2002-03 to 2024-25 only to test a multi-season win-probability model (`python -m src.multi_season`, results in `docs/findings_navya.md`). We use no outside data or scraping. The win-probability model is fit on 2025-26 with a 2-fold split by game, so its accuracy is always measured on games it did not learn from (`docs/win_probability.md`).

Raw play-by-play is not committed. The dashboard reads small aggregated files in `deploy/2025-2026/navya/`, rebuilt by the steps below.

## Run it

Python 3.12 or newer (3.13 tested).

```bash
python -m venv .venv
.venv/bin/pip install -r requirements.txt          # Windows: .\.venv\Scripts\pip.exe

# Only needed to rebuild deploy/ from the raw data:
python -m src.extract path/to/data-20261127T224816Z-1-001.zip --destination data/raw
python -m src.pipeline --season 2025-2026           # validate, rebuild lineups, win probability, metric (a few minutes)
python -m src.reliability --season 2025-2026        # split-season stability and shrinkage choice
python -m src.export_navya                          # aggregate files for the page -> deploy/2025-2026/navya
python -m src.navya_checks                          # backtest, minutes-load check, points-to-wins -> checks.json
python -m src.navya_checks2                         # plus-minus comparison, robustness, teammates, ahead/behind, fatigue
python -m src.decision_value                        # decision backtest in wins, pace check, win-probability grid for the page
python -m src.game_replay                           # Game replay tab: 40 close games, every bench call scored -> deploy/2025-2026/replay

python -m pytest
python -m streamlit run streamlit_app.py
```

**Rebuild everything with one command** (extract, pipeline, checks, replay and scouting files, then the tests):

```bash
bash rebuild.sh path/to/data-20261127T224816Z-1-001.zip
```

The committed `deploy/` files are enough to run the dashboard, so the extract and build steps are optional. If `data/processed/win_prob_grid.csv` is left from an older run, delete it before `src.pipeline` so the model is refit on 2025-26.

**Hosting:** Streamlit Community Cloud, branch `work-combined`, main file `app.py` (same page as `streamlit_app.py`), Python 3.12+.

## Structure

| Path | What it does |
|---|---|
| `streamlit_app.py` | Entry point; opens the Bench trust page |
| `app.py` | Hosted entry point; same page as `streamlit_app.py` |
| `pages/1_Bench_trust.py` | The dashboard (all tabs and pop-ups) |
| `src/game_replay.py`, `src/replay_ui.py` | Game replay: rebuild 40 close games, score every bench call against our pick (leave-one-game-out), and the replay tab |
| `src/extract.py`, `loading.py`, `cleaning.py` | Checksum-verified extraction and reading of the supplied season |
| `src/validation.py`, `validate_extra.py` | Game checks; games that can't be rebuilt reliably are set aside with a reason |
| `src/reconstruction.py`, `possessions.py` | Rebuild every stretch of play with its ten players; every point and second adds up |
| `src/win_prob.py` | One-season win probability and leverage |
| `src/metrics.py`, `opponent.py` | Context-matched lift, opponent adjustment, leverage weighting, game-bootstrap ranges |
| `src/sub_reasons.py`, `usage.py` | Why each substitute came in; trust (share of minutes in close-game moments) |
| `src/reliability.py`, `clutch.py`, `roles.py`, `replacement.py` | Stability tests, including the ideas we tested and dropped |
| `src/export_navya.py`, `navya_checks.py` | Dashboard data and the backtest / wins checks |
| `tests/` | Tests for each transformation, the metric and the page |
| `docs/` | Methodology, win probability, validation, findings |
| `coach_tool.py`, `src/interface.py` | Earlier detailed coach's tool (runs locally from `data/processed`) |

## Tests

`python -m pytest` runs the calculation, data-quality and page tests on small synthetic data, plus a smoke test that opens the dashboard on the committed `deploy/` data.

## Read more

- `docs/findings_navya.md`: what we found and the current dashboard
- `docs/methodology.md`: the metric in detail
- `docs/win_probability.md`: the win-probability model and its accuracy
- `docs/validation.md`: data checks
- `docs/AI_USE.md`: how we used AI tools
