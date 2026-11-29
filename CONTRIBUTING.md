# Teammate guide

Welcome. This is the USC MSBA Sixth Man Advantage submission (deck and repo lock **Thu Dec 3, 2026, 12:00 noon PST**; presentation Fri Dec 4). Read this first, then `docs/methodology.md`.

## How we work together

These are light norms so nobody's work gets overwritten, not rules about who does what.

- Make your own branch from `olga-dashboard` and open a pull request back into it. That way everyone can see and discuss a change before it lands. Please don't push to `main`.

```bash
git fetch origin
git switch -c yourname/short-topic origin/olga-dashboard
# ...work, run the checks below...
git push -u origin yourname/short-topic
# then open a PR on GitHub with base = olga-dashboard
```

- Pull (`git pull --rebase origin olga-dashboard`) before you start, and keep PRs focused so they're easy to review.
- If you see a better angle on the metric or the main dashboard view, say so in the team chat. Those choices shape the deck, so it helps to decide them together.
- A suggested rhythm: new features by Wednesday noon, then polish and rehearsal until the Thursday noon lock.
- `AGENTS.md` lists the data rules (also read by AI assistants): supplied data only, no raw or derived event data in Git, never fabricate results.

## Run it

Python 3.13. Put the supplied competition ZIP somewhere outside the repo.

```bash
python -m venv .venv
.venv/bin/pip install -r requirements.txt            # Windows: .\.venv\Scripts\pip.exe
python -m src.extract path/to/data-...zip --destination data/raw
python -m src.pipeline --season 2025-2026            # ~2-3 min; trains win-probability model on first run
python -m pytest
python -m streamlit run app.py
```

## Structure

| Path | What it does |
|---|---|
| `src/extract.py` | Safe, checksum-verified extraction of the supplied archive |
| `src/loading.py`, `src/cleaning.py` | Read the season CSV without type guessing; parse clocks, IDs, dates |
| `src/validation.py` | Fail-closed checks; ambiguous games are quarantined with a recorded reason |
| `src/reconstruction.py` | Rebuild fixed ten-player lineup segments; conserve every point and second |
| `src/win_prob.py` | Out-of-sample score-and-clock win probability and leverage index |
| `src/metrics.py` | Context-matched bench lift (central metric), stakes weighting, bootstrap intervals |
| `src/interface.py`, `src/visualization.py`, `app.py` | Streamlit dashboard |
| `tests/` | Synthetic-fixture tests for every transformation and the metric |
| `docs/` | Methodology, win-probability validation, data inventory, requirements matrix |

## The metric in one paragraph

For every stretch a reserve (a player who did not start that game) is on court, compare his team's scoring margin with the same team's own minutes **without him**, in the same situation (period phase, score-margin band, opponent starters on court, competition stage) and from **other games**. Sum the excess points, scale to 12 minutes, and shrink small samples toward zero. Optionally weight each minute by its **leverage**: how much one possession could swing win probability at that score and time. See `docs/methodology.md` and `docs/win_probability.md`.

## Current state (2025-26 season)

- 1,319 of 1,322 supplied games pass validation; 3 are quarantined with reasons (`data/processed/2025-2026/quarantine.csv` after running the pipeline).
- The win-probability model is fit on 2025-26 only (2-fold split by game, so it is always scored on games it did not learn from): Brier 0.164 vs 0.247 for a constant guess, well calibrated across deciles. No other season is used.
- 464 team-reserve pairs meet the default evidence threshold (30 matched minutes, 5 games). Median match coverage is about 90%.

## Ideas welcome

Nothing here is assigned. These are open questions we haven't explored yet. Pick one, change it, or bring your own angle. Fresh perspectives are the point.

- Does a reserve's lift hold up across the season, and how sensitive is it to the matching choices?
- Which players' stories are worth telling on stage, and what do their actual minutes look like in the play-by-play?
- How should the 5-6 minute pitch flow, and what will judges ask?
- What would make the dashboard instantly clear to a coach on a timeout? The live version (link in README) works but looks plain. Once we agree on direction, visual polish is wide open: layout, color, player cards, a "trust gap" chart of performance vs. how high-stakes a reserve's minutes are.
- Anything the current framing misses: matchups, closing lineups, foul trouble, pace...
