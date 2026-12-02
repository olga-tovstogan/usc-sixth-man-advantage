# Game replay

The first dashboard tab replays a real 2025-26 close game and puts our tool on the bench next to the coach.

## What is shown

- **Games:** the 40 season games (among games that passed validation) with a final margin of 5 or less, ranked by 4th-quarter win-chance swing (sum of absolute changes), lead changes (×0.05) and overtime (+0.5).
- **Win chance:** the in-season score-and-clock grid (`deploy/2025-2026/navya/win_prob_grid.csv.gz`) looked up at every score change; the final row is set to the observed result (0 or 1). It knows only score and time, not players.
- **Bench calls:** every substitution where a reserve (not in either starting five) checked in, from `src.sub_reasons.tag_substitutions`, excluding garbage time. Each is paired with the player who left.

## How each call is judged (`src/game_replay.py`)

1. **Options:** the team's reserves who played in this game and were on the bench at that moment, not counting players swapped at the same stoppage, plus the player the coach sent in.
2. **Ranking, leave-one-game-out:** the same leverage-weighted, opponent-adjusted lift as the *During the game* card (480-minute shrinkage prior, at least 15 matched minutes in 3+ games), computed from `moments.parquet` **without the replayed game**, for this kind of moment: game phase, score band, opponent starters on the floor. If too thin, the moment widens (any opponent lineup, then any time, then all bench minutes) and the scope is stored.
3. **Verdict:**
   - `match`: the coach's player is the best option or within 0.5 points per 12 minutes of it.
   - `ours`: a better option beats the coach's player by 0.5+; we show the win-chance difference.
   - `no_edge`: no option is at +0.5 or better.
   - `no_read`: the coach's player has too little history in this kind of moment to compare.
   - One voice with the *During the game* card: a reserve labelled "Rethink close-game minutes" in the season view is never our pick, and a coach sending one in is never a `match` (`coach_rethink` in `subs.csv`).
4. **Win-chance difference** (`ours` only): `decision_value.wp_gain`, the points gap over one typical 4.3-minute stint times the slope of win chance at that score and time.

## What it does not claim

This is a hindsight replay with an observational measure. A positive difference says the season record (excluding this game) favoured another reserve by that much in that kind of moment; it is not proof that the substitute would have changed the result, and it ignores fatigue, matchups and injuries the log does not record. The per-team sums on the tiles add stint-level estimates and are a rough size, not a forecast.

## Files

`deploy/2025-2026/replay/games.csv`, `timeline.csv.gz` (score changes only), `subs.csv`. Rebuilt by `python -m src.game_replay` from the supplied CSV; tests in `tests/test_game_replay.py`.
