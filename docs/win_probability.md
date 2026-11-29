# Win probability and leverage

> **navya branch (2026-11-29):** the case allows one season only, so the pipeline now fits the model on 2025-26 itself (`build_in_season`), with a 2-fold game cross-fit for honest evaluation. Out-of-fold Brier 0.1638 (log loss 0.4827) vs 0.1628 for the original 10-season model, so dropping earlier seasons costs almost nothing. Calibration stays within ~2 points per decile. Sanity: tied at tip 0.56 home WP (leverage 1.2); tied with 30 s left leverage 6.0; up 20 with 10 min left WP 0.995, leverage 0.12. The multi-season `build` below is kept for reference only.

`src/win_prob.py` adds game-state context the matched bench metric can use: a win probability for the home team at every score margin and clock state, and a leverage index for how much one possession can move that probability.

## Inputs (observed)

From each supplied season file: `game_id`, `period`, `remaining_time`, `home_score`, `away_score`. The final row of each game gives the outcome. Games whose last row is tied are dropped (incomplete records).

## Model

- Training: regular season, play-in and playoff game states from 2015-16 through 2024-25 (4,580,535 distinct states).
- Hold-out: 2025-2026, the analysis season, never used in training.
- Features: home margin, seconds remaining (regulation clock; overtime uses seconds left in that overtime), and margin / sqrt(minutes remaining + 1).
- Estimator: scikit-learn `HistGradientBoostingClassifier` constrained so win probability can only rise with margin.

## Leverage index

Leverage = |WP(margin + 3) - WP(margin - 3)| / 3, averaged over a one-minute clock window, then divided by its average over all observed 2025-2026 states. 1.0 is an average moment. A tie with 30 seconds left is about 6; a 20-point lead with 10 minutes left is about 0.1.

## Hold-out validation (2025-2026)

- Log loss 0.4785; Brier 0.1628 vs 0.2469 for a constant prediction.

| Predicted bin | Mean predicted | Observed home win rate | States |
|---|---|---|---|
| (-0.001, 0.1] | 0.025 | 0.028 | 48,745 |
| (0.1, 0.2] | 0.148 | 0.140 | 21,700 |
| (0.2, 0.3] | 0.252 | 0.248 | 29,232 |
| (0.3, 0.4] | 0.351 | 0.355 | 36,746 |
| (0.4, 0.5] | 0.457 | 0.452 | 52,817 |
| (0.5, 0.6] | 0.554 | 0.555 | 67,690 |
| (0.6, 0.7] | 0.648 | 0.640 | 72,142 |
| (0.7, 0.8] | 0.745 | 0.746 | 42,760 |
| (0.8, 0.9] | 0.849 | 0.839 | 39,138 |
| (0.9, 1.0] | 0.973 | 0.975 | 74,301 |

## Limitations

Possession, timeouts, bonus/foul situation and team strength are not inputs. Win probability describes an average matchup at that score and clock, which is what a leverage weight needs, but it is not a team-specific forecast. Leverage weighting is an analytical choice, not an observed quantity.

## Reproduce

```
python -m src.win_prob            # writes data/processed/win_prob_grid.csv and win_prob_eval.json
python -m pytest tests/test_win_prob.py
```
