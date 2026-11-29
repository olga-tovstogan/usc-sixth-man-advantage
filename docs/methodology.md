# Context-matched bench lift

## Strategic question and scope

Which game-bench reserve has the strongest observed rotation fit for this team's selected score, time, and opponent starter-load situation?

This is a retrospective, one-season decision aid. The selected season is supplied to the pipeline; the dashboard does not compare seasons. Observed lineup scoring is separated from the inference of contextual fit and from the recommendation to review a reserve for a rotation role. The score is not a causal player-impact estimate or a forecast of a future game's outcome.

## Observation unit

A segment has a fixed valid ten-player lineup within one period. Event source order breaks ties, including repeated `play_id` values. Scoring uses each individual event's scoreboard change and supplied lineup snapshot. Same-clock free throws can occur before and after substitutions, so an entire clock group must not be collapsed before attribution.

The reconstruction workflow retains zero-duration rotations in its audit output. The metric uses only positive-duration segments, on both sides of the comparison, and never divides by zero or reallocates instantaneous scores to manufacture exposure. Its numerator therefore refers to the eligible positive-duration segment universe; it is not the player's complete conventional plus/minus.

Game starters are the five players in the team's valid opening lineup. A player is a reserve only in games where that player did not start. A starter returning after rest is not a bench player for this analysis. A player who starts one game and comes off the bench in another is treated accordingly. The names in lineup fields are the available player keys within team/game; no external roster is joined.

## Entry-context cells

Match on all of the following:

| Dimension | Exact definition |
|---|---|
| Team | Same supplied team identity |
| Competition category | Exact supplied `data_set` value |
| Period phase | Q1, Q2, Q3, Q4 early with more than 360 seconds remaining, Q4 late with 360 or fewer seconds remaining, or overtime |
| Entry margin | Trailing by 16+, trailing by 6–15, within 5 either way, leading by 6–15, or leading by 16+ |
| Opponent starter load | 0–2 or 3–5 players from the opponent's opening starting lineup |

Context is measured at segment entry. A segment can cross a score-margin band or the six-minute fourth-quarter boundary without a lineup change; the entry label remains fixed. Opponent starter load describes personnel role and is not a player-quality rating. Overtime periods are grouped together. Current implementation does not match exact teammate lineups, exact opposing player identities, home/away status, or continuous remaining time. These are explicit limits of the grouping.

## Comparison construction

For player `p` and segment `j`, comparison set `C_j` contains positive-duration segments that:

1. Match every entry-context dimension above.
2. Have `p` off court, whether the replacement lineup consists of starters, reserves, or both.
3. Belong to games other than `j`'s game.

The same candidate's on-court time is excluded even in games where that player started. A game counts toward baseline support only if it has positive off-court minutes in the context. Require at least 10 comparison minutes and at least three other comparison games. If either condition fails, the segment is unmatched. There is no broader-cell fallback, zero imputation, or synthetic benchmark.

Let `n_k` be the team's net score change in comparison segment `k` and `m_k` its minutes. The baseline is:

```text
b_j = sum(n_k for k in C_j) / sum(m_k for k in C_j)
```

The algorithm subtracts player-on-court sufficient statistics from same-team context totals, then removes the focal game's remaining off-court statistics. Tests independently verify those exclusions. Benchmarks are calculated using the full selected team-season before dashboard filters. Scenario filters select the exposures summarized; they do not silently re-estimate a different baseline. Opponent, player, or game filters therefore do not restrict the benchmark to only that displayed opponent or game.

## Central calculation

For the matched selected bench segments of one player:

```text
M = sum(m_j)
E = sum(n_j - b_j * m_j)
raw_lift = 12 * E / M
displayed_lift(lambda) = 12 * E / (M + lambda)
default lambda = 480 minutes   # chosen out of sample, see docs/validation.md
```

The unshrunk units are points of margin above the contextual off-court benchmark per 12 minutes. The displayed score multiplies that rate by `M/(M+lambda)`, pulling small-sample comparisons toward zero. This fixed neutral pseudo-exposure is a transparent stabilization choice, selected empirically rather than as a fitted Bayesian posterior. The default was chosen by an out-of-sample check (docs/validation.md): first-half-of-season lift with lambda = 480 best predicted second-half lift. The interface supports sensitivity checks at 0, 60, 120, 240, 480 and 960 minutes. Rankings that change materially across these choices need additional review.

Aggregate excess points and exposure before division. Averaging segment rates would give a one-second stint the same influence as a long rotation and is not used. Simultaneous reserves share team outcomes; do not sum their scores as if they were separate points contributed.

## Samples and intervals

The default display rule requires 30 matched minutes in at least five games. Those are descriptive screening thresholds, not statistical significance or proof of stable skill. The application exposes total positive-duration bench minutes, matched minutes, distinct matched games, matched segments, and match coverage:

```text
coverage = matched selected minutes / all selected positive-duration bench minutes
```

Each player summary optionally has a 90% descriptive game-cluster bootstrap interval. Sum excess points and exposure within each game, draw the same number of games with replacement 300 times, recompute the displayed score including its fixed prior for each draw, then take the interpolated 5th and 95th percentiles. A stable player/team-specific seed makes the display reproducible. Fewer than two matched games produces no interval. Empty or fully unmatched selections produce an unavailable score, never a zero result.

These intervals hold context benchmarks fixed. They capture sampled within-player game variation, not full benchmark uncertainty, arbitrary model-choice uncertainty, unmeasured confounding, future prediction error, or joint uncertainty in comparisons between two players. A positive interval does not establish a causal effect. Teammates' estimates are correlated because they share possessions and rotations. Choosing the highest-scoring player after many comparisons can exaggerate apparent differences.

## Pace and leverage boundaries

The supporting action-rate proxy is the number of both-team shot and turnover event rows per minute of segment exposure. It is an observable activity measure, not possessions, pace per 48 minutes, or a possession-efficiency denominator. Free throws and offensive rebounds make those concepts different. Source `possession` and `team_possession` do not supply a validated possession counter.

Win-probability leverage is a supporting layer, documented in `docs/win_probability.md`. A score-and-clock model is trained on the supplied 2015-16 through 2024-25 seasons and evaluated out of sample on the analysis season. Each segment receives a leverage value: the mean leverage index at entry and exit, where 1.0 is an average moment. The summary then reports:

```text
avg_leverage   = sum(L_j * m_j) / sum(m_j)                       # how high-stakes the reserve's matched minutes were
leverage_lift  = 12 * sum(L_j * e_j) / (sum(L_j * m_j) + lambda)  # e_j = n_j - b_j * m_j, same benchmark as lift
```

The benchmark `b_j` and the matching rules are unchanged; leverage only reweights the same excess points toward high-stakes minutes. Segments also carry `wp_start` and `wpa` (team win-probability change) for display. Leverage is a model-based weight, not an observed quantity or a causal counterfactual, and the model has no possession, timeout, foul or team-strength inputs.

## Interpretation limits

Coach selection, teammate strength, opponent quality, injuries, role, fatigue, game plan, and changing within-segment conditions remain uncontrolled. Exact matching does not make the observed off-court lineups interchangeable with a proposed substitution. Same-season baselines include games later than an individual exposure, so this is retrospective analysis rather than a time-ordered prediction study. Data-quality exclusions can affect who is represented and must be reported alongside coverage. Source names may not reliably distinguish every person across a season. A sparse or unavailable estimate is a limitation, not evidence that a reserve is ineffective.

Use a favorable comparison to identify rotations and events worth coaching review. Do not interpret the displayed value as guaranteed extra points, an isolated player contribution, or a reason to override information about current availability and tactics that the dataset does not contain.

## Reproducibility

`src/metrics.py` contains the context definitions, matching rules, formula, and deterministic resampling. `tests/test_metrics.py` uses clearly synthetic test-only fixtures to verify leave-game-out and player-off exclusions, game-specific bench eligibility, matching thresholds, context boundaries, duration weighting, zero-duration policy, unmatched coverage, parameter sensitivity, empty selections, and malformed input handling. Synthetic fixtures are never presented in the dashboard as competition results.
