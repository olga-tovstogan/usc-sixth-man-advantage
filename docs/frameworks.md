# Three candidate frameworks

All candidates use only the supplied season. Observed score changes are team outcomes. None identifies the causal contribution of an individual player. The initial application implements only framework 1.

## 1. Context-matched bench lift — selected

**Decision.** For this team, which game-bench reserve has the strongest observed rotation fit in the selected score, period, and opponent starter-load situation? Use the result to choose which reserve to review for that rotation role.

**Exact metric.** For reserve `p` in segment `j`, let `m_j` be positive-duration minutes, `n_j` the team score-margin change, and `b_j` the net points per minute from eligible comparison segments. Comparisons must have the same team, supplied competition category, entry-period phase, entry-margin band, and opponent starter-count band. They must have `p` off court and belong to other games. Require at least 10 comparison minutes across at least three other games. Let `E = sum(n_j - b_j*m_j)` and `M = sum(m_j)` over matched selected bench segments. The displayed lift is `12*E/(M+60)`; the unshrunk rate is `12*E/M`. Units are points of margin above the contextual off-court benchmark per 12 minutes, with the displayed estimate pulled toward zero using 60 neutral pseudo-minutes.

**Required fields.** Game and source-event order; period and remaining clock; both scores; all ten lineup names; substitution entry/exit fields to validate transitions; team identity; supplied competition category; opening lineup for game-specific bench status and opponent starting-player count. Stable numeric player identifiers in lineup columns would be preferable, but are not supplied there.

**Beyond box scores.** A reserve's raw net margin is compared with observed same-team, same-context alternatives. Bench status is determined for each game. Sample exposure, benchmark coverage, and sensitivity to small samples are explicit.

**Context.** Entry margin, quarter and late fourth-quarter phase, competition category, and opponent starter load. Exact opponent and lineup names remain available for inspection. The action-rate proxy is supporting context; it is not a possession count. No win-probability estimate is claimed.

**Assumptions and limits.** The selected context bins are a useful descriptive grouping, not proof that alternatives are exchangeable. Teammate skill, opponent quality, player health, coaching selection, score dynamics within a stint, and many other factors remain uncontrolled. The opponent starter count is a role descriptor, not a difficulty rating. Same-season benchmarks make this retrospective. Shrinkage strength is a disclosed design choice, not an empirically estimated prior.

**Sample concerns.** Exact matching can leave much of a player's exposure unmatched. The application reports matched and total minutes, games, and coverage rather than filling sparse cells. Default display eligibility is at least 30 matched minutes in five games, but passing those thresholds does not establish reliability. An optional 90% game-cluster bootstrap interval describes variation with fixed benchmarks; it does not include full benchmark uncertainty or remove confounding.

**Dashboard.** One ranked dot-and-interval comparison centered on zero. Supporting controls select the coaching scenario and sample thresholds. The drill-down shows actual stints and lineups so a coach can examine why a player appears suitable.

**Why selected.** This framework uses the observed lineup, clock, score, and substitution structure without pretending that possession counts or a calibrated win-probability model exist. It produces one interpretable comparison while preserving event-level auditability, withholding unsupported matches, and exposing small samples. It is more defensible than relying on brief before/after scoring runs or estimating sparse two-player interactions in the first version.

## 2. Post-entry stabilization

**Decision.** Which reserve should the coach consider when the team needs to stop a negative run?

**Exact candidate metric.** At a verified bench-player entry, require the player to be off court for the entire preceding 120 seconds and on court for the entire following 120 seconds, all within the same period and valid event coverage. Define `T = net_margin_change_after_120s - net_margin_change_before_120s`. Summarize the game-clustered mean turnaround by entry margin and period. An eventual improved implementation would compare this turnaround with comparable entry opportunities and disclose overlap handling.

**Required fields.** Game/source order, valid clock, scores, substitution entry/exit, player lineups, opening starters, and team identity.

**Beyond box scores and context.** Measures whether the team's trajectory changes around a substitution rather than accumulating full-game totals. Captures the entry score, time, and opponent lineup, with explicit pre-entry and post-entry windows.

**Assumptions and limits.** A bad run often improves without a substitution; regression to the mean, timeouts, simultaneous substitutions, tactical adjustments, and shooting luck can create apparent stabilization. The arbitrary two-minute horizon may miss longer defensive or offensive effects. The measure is descriptive, not the effect of the substitution.

**Sample concerns.** Full windows exclude entries near period boundaries and short appearances. Entries and windows overlap, so raw entry counts overstate independent evidence. Game-level resampling and exposure/coverage disclosures are necessary. Using truncated windows without time normalization would be invalid.

**Dashboard.** A single before-to-after turnaround comparison with entry-context filters and a small event timeline in the drill-down. Not implemented in this version because its short windows and regression-to-the-mean problem make it harder to defend as the primary recommendation.

## 3. Reserve–partner lineup fit

**Decision.** Which available teammate should share the floor with a particular reserve in a selected situation?

**Exact candidate metric.** For reserve `p` and partner `q`, compare `12*(r_with - r_without)`, where `r_with` is the team's total net points divided by minutes with `p` and `q` both on court, and `r_without` is the same rate with `p` on court and `q` off court. First compute differences within the same supplied category, entry-margin band, period phase, and opponent starter-count band; aggregate cell differences using the joint observed minutes in the `with` group. Require exposure in both groups and disclose unmatched cells. A later implementation should use other-game comparisons and game clustering as in framework 1.

**Required fields.** All fields for framework 1, especially validated lineup membership and game-specific bench status. Numeric lineup identifiers would reduce ambiguity from name changes or duplicate names.

**Beyond box scores and context.** Focuses on reserve–teammate combinations rather than an individual box-score ranking. Conditions on score/time and opponent lineup structure.

**Assumptions and limits.** Coaches select pairs for reasons not observed in the data. Remaining teammates and exact opponent personnel differ. A difference between pair configurations is not an isolated interaction effect. Testing many pairs produces selection bias unless an explicit validation strategy is added.

**Sample concerns.** Pair-by-context cells become sparse rapidly, especially in late-game and playoff situations. Only a few rotations may account for apparent advantages. Shrinkage and held-out evaluation would be needed before a strong tactical recommendation.

**Dashboard.** A focused partner comparison for one reserve, with minutes and coverage in both configurations. Deferred because the initial tool needs broader support and fewer discretionary comparisons.

## Competition requirements still unavailable

The dataset supplies enough score, clock, outcome, and lineup information to explore a later internally trained win-probability model. A validated and calibrated win probability, marginal leverage weight, reliable possession identifier, player availability, and coach intent are not present in the current analysis. This version labels those requirements as unsupported rather than replacing them with invented values. Source `possession` names a jump-ball recipient, and `team_possession` is a team label; neither is a validated possession sequence.
