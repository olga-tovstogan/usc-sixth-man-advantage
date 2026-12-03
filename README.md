# Sixth Man Advantage: The Bench Trust Gap

[![The Bench Trust Gap: what it's worth league-wide and for your team](docs/images/hero.png)](https://usc-sixth-man-advantage-ss99ccppyznxqry94fkqdf.streamlit.app/)

**In the minutes that decide close games, coaches often send in the bench players their team does worse with. We show who should go in instead, and what it is worth in wins.**

USC Sports Data Analytics Case Competition, November 2026 (MSBA round 1).

**[Live app](https://usc-sixth-man-advantage-ss99ccppyznxqry94fkqdf.streamlit.app/)** · **[How we know it holds up](docs/how_we_know_it_holds_up.md)** · **[Methodology](docs/methodology.md)** · [Findings](docs/findings_navya.md)

* * *

## The problem

- **Trust barely tracks help.** Across 464 reserves, a player's share of close-game minutes and how much their team actually gains with them on the court are almost unrelated (r 0.12).
- **Coaches keep leaning on the wrong players.** In the second half of the 2025-26 season, coaches gave players we'd flag "rethink" **2,712** close-game minutes and players we'd flag "play more" only **986**.
- **It costs wins.** Moving some of those minutes to the same team's better options, never more than doubling anyone's minutes, is worth about **5 to 13 wins** league-wide (a model estimate; about 9 at the middle).

## What the Bench Trust Gap does

|  |  |
|---|---|
| **1 · Pregame card** | A late-game call sheet: one first sub when up big, close, or down, and who to hold back. Pick the next opponent for the best sub against their starters and their bench, plus past games against them. |
| **2 · Make the call live** | Pick the minutes left, the score and their lineup. Get one name to send in, its win-chance value, and a Solid or Thin evidence tag. The opponent picked on the Pregame card shows as a label; the pick itself uses the whole season. |
| **3 · Watch a game** | Replay any of your games. Press Play or step through each bench call and see whether it matched our pick, what ours was worth, and the biggest missed call. |
| **4 · Plan the season** | The league map of impact vs. trust, your team's verdict, the wins left on the bench, and a slider for moving close-game minutes. |

[![Make the call live](docs/images/make-the-call.png)](docs/images/make-the-call.png) [![Pregame card](docs/images/pregame-card.png)](docs/images/pregame-card.png) [![Watch a game](docs/images/watch-a-game.png)](docs/images/watch-a-game.png)

## How it was built

1. **Rebuild every stretch of play.** From the supplied play-by-play, we rebuild who was on the court for every second, so every point and every minute adds up.
2. **Measure each substitute in context.** For every bench player: how much better (or worse) their team does with them on the court than the same team does in the same kind of moment without them, in points per 12 minutes. Same moment means same score gap, time left and opponent lineup, taken from other games.
3. **Weight by what's at stake.** Each minute counts by how much it could swing the result (win-probability leverage). Results are adjusted for opponent strength, and small samples are pulled toward zero.
4. **Compare with how coaches actually use them.** Impact vs. share of close-game minutes gives the "play more" and "rethink" calls, and every page points back to the same number.

## Technical highlights

- **One number everywhere** — the coach's card, the pregame sheet, the replay and the season plan all use the same leverage-weighted, opponent-adjusted measure.
- **Backtested on the season itself** — labels built on games up to Jan 17 predict second-half impact (r 0.37). Coaches' first-half trust does not (r -0.05).
- **Honest replays** — every bench call in a replayed game is judged with that game left out, so we never grade a call with its own result.
- **One voice** — a player flagged "rethink" for the season is never named as the pick on any page.
- **Plain numbers on screen** — no ranges or correlations in the app. Solid/Thin tags show the evidence, and the full statistics are in [docs/how_we_know_it_holds_up.md](docs/how_we_know_it_holds_up.md).

**Stack:** Python · pandas · Streamlit · Altair · pytest

## Data

We use only the play-by-play supplied by the organizers, with no outside data or scraping. Every number in the app comes from the **2025-26** season, including the win-probability model. Older supplied seasons were rebuilt only to check that the model and the findings hold up. Raw play-by-play is not committed: the app reads small aggregated files in `deploy/2025-2026/`.

## Team

USC MSBA

- Navya Gupta — [@navyagup014](https://github.com/navyagup014)
- Olga Tovstogan — [@olga-tovstogan](https://github.com/olga-tovstogan)
- Kirsten Bali
- Hazel Yang

## Run it yourself

Python 3.12 or newer (3.13 tested).

```
python -m venv .venv
.venv/bin/pip install -r requirements.txt     # Windows: .venv\Scripts\pip install -r requirements.txt
python -m pytest
python -m streamlit run streamlit_app.py
```

The committed `deploy/` files are enough to run the app. To rebuild everything from the supplied archive (extract, pipeline, checks, replay and scouting files, then the tests):

```
bash rebuild.sh path/to/data-20261127T224816Z-1-001.zip
```

<details>
<summary>Step-by-step rebuild</summary>

```
python -m src.extract path/to/data-20261127T224816Z-1-001.zip --destination data/raw
python -m src.pipeline --season 2025-2026     # validate, rebuild lineups, win probability, metric
python -m src.reliability --season 2025-2026  # split-season stability and shrinkage choice
python -m src.export_navya                    # aggregate files for the app -> deploy/2025-2026/navya
python -m src.navya_checks                    # backtest, minutes-load check, points-to-wins
python -m src.navya_checks2                   # plus-minus comparison, robustness, teammates, fatigue
python -m src.decision_value                  # decision backtest in wins, win-probability grid
python -m src.game_replay                     # replay scoring rules
python -m src.scouting                        # every game scored for Watch a game and the pregame card (~8 min)
```

If `data/processed/win_prob_grid.csv` is left from an older run, delete it before `src.pipeline` so the model is refit on 2025-26.
</details>

**Hosting:** Streamlit Community Cloud, branch `work-combined`, main file `streamlit_app.py` (`app.py` opens the same page).

## AI tool disclosure

We used Claude (Anthropic), through Claude Code, to write and refactor most of the Python code, run analyses and checks, draft documentation and dashboard wording, and draft the first version of the slides. The team chose the question, the metric and what the dashboard shows, checked every AI suggestion before keeping it, and can explain and defend the methods. No AI tool supplied data or numbers: everything comes from the organizers' play-by-play through the code in this repository. Details: [docs/AI_USE.md](docs/AI_USE.md).

## About

The full method, data checks and limits are in [docs/methodology.md](docs/methodology.md), [docs/win_probability.md](docs/win_probability.md), [docs/validation.md](docs/validation.md) and [docs/how_we_know_it_holds_up.md](docs/how_we_know_it_holds_up.md).
