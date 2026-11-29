# Competition requirements and available evidence

This matrix distinguishes supplied facts, reproducible derivations, and unsupported claims. Availability does not imply that every possible analysis is implemented.

| Requirement | Classification | Evidence and treatment |
|---|---|---|
| Season, competition stage, game, date | Directly available | `data_set,game_id,date`; dates and identifiers need validated normalization. Dashboard uses one selected season. |
| Team and opponent | Directly available in 2025-2026 | `away_team,home_team,team`; opposite side is safely derivable. Older schemas require validated team inference or explicit rejection. |
| Player identities | Directly available, limited | Lineup/substitution names; event `player` often contains numeric ID/name. Names lack a universal roster identifier, so analysis is team-season-name based. |
| Game starters and bench membership | Safely derivable | Opening first-period lineup defines starters for that game. Starter status is not a season-wide property. No guessing if opening lineup is invalid. |
| Event order and substitutions | Directly available with caveats | Original source-row order breaks tied `play_id` values. Latest exit/entry rows are separate transactions. |
| Period and game clock | Directly available | `period,remaining_time`; regulation and overtime clocks validated. Reversals quarantine games. |
| Scores and margin | Directly available / safely derivable | `away_score,home_score`; signed team margin and rowwise score changes are derived, reconciled with event points and final scores. |
| On-court lineups | Directly available with validation | `a1..a5,h1..h5`; incomplete substitution snapshots are transitional. Non-substitution ambiguity is quarantined. |
| Rotation segments and exposure | Safely derivable | Valid stable lineups split at lineup changes and period boundaries; duration and score conservation tested. Zero-duration scoring is retained for reconciliation but excluded from exposure-based metrics. |
| Opponent-lineup context | Directly available / safely derivable | Full opposing names retained for audit; opposing game-starter count is a matching context, and an opponent-strength adjustment (`src/opponent.py`: mean shrunk net rating of the five opponents on court) credits reserves who faced stronger lineups than usual for that situation. |
| Exact possessions | Unsupported as a supplied count; estimated | `possession` is a recipient name and `team_possession` labels a team, so there is no ordered possession ID. `src/possessions.py` estimates possessions per stretch with the standard FGA - OREB + TOV + 0.44 x FTA formula (~96 per game); used for the opponent-strength rating, not claimed as exact. |
| Pace context | Partially derivable | Estimated possessions give an approximate pace. The headline metric is per 12 minutes and compares each reserve with their own team in the same score, clock and opponent situation, so a team's usual speed is in its own baseline. The dashboard states this in its limits. No separate pace-adjusted model. |
| Calibrated win probability or leverage | Implemented, single season | `src/win_prob.py` (`build_in_season`): score-and-clock model fit on 2025-26 only, scored out of fold with a 2-fold split by game. Brier 0.164 vs 0.247 for a constant guess, calibration within about 2 points per decile (`docs/win_probability.md`). Leverage = WP swing of a 3-point change, normalised to 1.0 for an average moment; high leverage = 1.5 or more. Every bench minute in the headline metric is weighted by it. |
| Lineup synergy or individual causal impact | Unsupported as a causal finding | Observed lineup associations are available, but coaching selection, teammate quality, injuries, role and opponent strength are confounders. |
| Situational reserve comparison beyond box scores | Safely derivable | Context-matched off-court comparison, other-game benchmarks, explicit matched coverage and exposure shrinkage. Raw plus/minus alone is not the contribution. |
| Interactive dashboard | Implemented | `streamlit_app.py` opens `pages/1_Bench_trust.py`: During the Game (one recommendation per moment) and After the Season (trust vs impact map, wins left on the bench, what-if), one metric throughout, with ranges, sample minimums and a validation pop-up. Smoke-tested in `tests/test_bench_trust.py`. |
| Public/shared hosted submission and presentation | Open | Deploy `streamlit_app.py` (Python 3.12+); repository access for judges, the deck and the Google Form submission are due by the Dec 3, 2026 noon PST lock. |

The requested context (score margin, time and period, opponent lineups, pace, win-probability leverage) is covered: leverage and opponent lineups directly in the headline metric, pace through own-team situation matching and estimated possessions, with exact possessions still unavailable from the supplied fields. All of it uses the supplied 2025-26 season only.
