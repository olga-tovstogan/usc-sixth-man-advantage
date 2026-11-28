# Teammate guide

Welcome. This is the USC MSBA Sixth Man Advantage submission (deck and repo lock **Thu Dec 3, 2026, 12:00 noon PST**; presentation Fri Dec 4). Read this first, then `docs/methodology.md`.

## Workflow

- `main` holds the initial foundation only. **Never push to `main`.**
- The working branch is `olga-dashboard`. Do not push to it directly either.
- Make your own branch from it, and open a pull request back into `olga-dashboard`. Olga reviews and merges.

```bash
git fetch origin
git switch -c yourname/short-topic origin/olga-dashboard
# ...work, run the checks below...
git push -u origin yourname/short-topic
# then open a PR on GitHub with base = olga-dashboard
```

- Keep PRs small and about one thing. Pull (`git pull --rebase origin olga-dashboard`) before you start each session.
- Want to change the metric or the dashboard's main view? Open an issue or message the team first. Those choices drive the deck.
- Follow `AGENTS.md` (also read by AI assistants): supplied data only, no raw or derived event data in Git, never fabricate results, label observed data vs inference vs recommendation.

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
- The win-probability model is trained on 2015-16 to 2024-25 and tested on 2025-26: Brier 0.163 vs 0.247 for a constant guess, well calibrated across deciles.
- 464 team-reserve pairs meet the default evidence threshold (30 matched minutes, 5 games). Median match coverage is about 90%.

## Open work (claim one in the team chat)

- Robustness: split-season reliability of the lift, sensitivity to the prior and matching bands
- Findings: case studies to check on film/play-by-play for the deck
- Deck and 5-6 minute pitch script; Q&A prep sheet
- Dashboard polish and hosted deployment check
