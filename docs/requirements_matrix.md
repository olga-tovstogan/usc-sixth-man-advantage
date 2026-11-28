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
| Opponent-lineup context | Directly available / safely derivable | Full opposing names retained for audit; opposing game-starter count supplies a coarse matching context. Starter count does not measure opponent strength. |
| Exact possessions | Unsupported as a supplied count | `possession` is a recipient name and `team_possession` labels a team. Neither is an ordered possession ID. No exact possession count or offensive rating is claimed. |
| Pace context | Partially derivable | Shot-plus-turnover actions per minute is a disclosed activity proxy. It is not possessions per 48 minutes and is not a pace-adjusted impact model. |
| Calibrated win probability or leverage | Unsupported in current implementation | Score, time, possession-team labels and game outcomes could support a separately validated model; no supplied calibrated probabilities exist. Do not label margin/time buckets as win probability. |
| Lineup synergy or individual causal impact | Unsupported as a causal finding | Observed lineup associations are available, but coaching selection, teammate quality, injuries, role and opponent strength are confounders. |
| Situational reserve comparison beyond box scores | Safely derivable | Context-matched off-court comparison, other-game benchmarks, explicit matched coverage and exposure shrinkage. Raw plus/minus alone is not the contribution. |
| Interactive dashboard | Implemented locally, subject to verification | One decision visualization with supported filters, samples, limitations and event audit. |
| Public/shared hosted submission and presentation | Future deliverables | Current repository stays private; no deployment, pull request, merge, or submission is authorized. User separately authorized four write-access invitations. |

The requested context includes win-probability leverage and pace. This initial framework only partially satisfies that breadth: it provides score/time/opponent-lineup context and an activity proxy, while explicitly leaving calibrated win probability and exact possession reconstruction unavailable. Treat these as development gaps, not completed requirements.
