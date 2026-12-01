# Findings log (navya branch, 2025-26 only)

Numbers come from `python -m src.pipeline`, `python -m src.reliability` and `python -m src.navya_checks`. Items 1-16 are the exploration log; the dashboard section below describes the page as it is now.

| Item | Finding |
|---|---|
| 1 | Olga's pipeline reused. Win-prob model refit on 2025-26 alone (2-fold game cross-fit): Brier 0.164 vs 0.163 with 10 seasons. |
| 2 | 91,404 stints with possessions (~96/game). All-bench units play at leverage 0.40; one-reserve units at 1.15. |
| 3 | Corr(impact, high-leverage minute share) = 0.12 across 464 reserves: trust barely tracks impact. 24 clearly underused, 33 clearly overtrusted. |
| 4 | Bench entries: 43% rest, 20% timeout, 13% garbage, 9% opponent run, 8% quarter start, 7% foul trouble. Foul-trouble entries are the weakest bench minutes (-1.0/12). |
| 5 | Opponent adjustment changes rankings little (r 0.998) because context matching absorbs most of it; raises split-half reliability 0.29 -> 0.33. |
| 6 | Median reserve has 39 matched high-leverage minutes. Shrinkage prior 480 minutes (the value that best predicted second-half lift from first-half lift); minimum 30 matched minutes in 5 games (464 eligible reserves, 385 in the default primary-reserve view). An earlier draft used a 120-minute prior; it is no longer used. |
| 7 | Value vs the replaced player correlates 0.93 with lift; Denver reserves replacing Jokic rank lowest. |
| 8 | Replacement metric repeats poorly (split-half r 0.05-0.13 vs 0.33 for context lift), so it is a drill-down, not the headline. Clutch gap (high minus low leverage rate) is not a repeatable trait (r 0.03, 213 reserves); 39 of 284 reserves show a "significant" gap vs ~28 expected by chance. |
| 9 | Validation (on top of Olga's quarantine of 3 games and exact point/second conservation): every shooter, rebounder, turnover and FT player is in his team's on-court five (100%); 1,319/1,319 games have 5 distinct starters per side; every stint has 5 players; 82,456/82,456 sub exits paired, no self-swaps; max 6 PF; ~96 possessions/game; WP grid monotone in margin; scores never decrease. |
| 10 | Bench share of player-minutes 30% (HOU) to 44% (MEM). Most teams shorten the bench when it is close and late (median high-leverage tilt 0.96); SAS goes furthest (0.81), BKN leans on its bench most (1.12). Denver's bench is the league's worst (-10 per 100 reserve possessions); SAC (+2.5) and MIL (+2.1) best. |
| 13 | Team-relative trust (share vs own team's bench) barely changes the picture: corr with impact 0.13 (was 0.12). |
| 14 | Coach allocation score (corr of reserve impact with high-leverage share, per team): OKC, NYK, CHI +0.55, TOR +0.53, ORL +0.51; HOU -0.48, DEN -0.42, MIN -0.34. Teams that allocate better have better benches (r 0.30). Only 4-10 reserves per team, so read as directional. |
| 11 | Role consistency: a reserve's gap between unplanned (foul trouble, opponent run) and planned entries does not repeat across halves (r -0.05, 296 reserves). Lineup fit with specific starters does not repeat either (r 0.02, 1,313 pairs with 40+ min per half). One season supports one number per reserve, not split-by-split profiles. |
| 15 | Emergency-entry readiness: computed (entry_split.csv; e.g. Cam Spencer MEM +3.8, Jamir Watkins WAS +3.0 on unplanned entries) but item 11 shows the gap is noise, so show it only as context. |
| 16 | Sub pairing matrix: data in replacement_pairs.csv / lineup_fit.csv, but pair effects are not repeatable, so not recommended as a decision feature. |
| 12 | Hero page `pages/1_Bench_trust.py`, opened by `streamlit_app.py`. See "Dashboard (current)" below. The shot-map drill-down was removed (it added clutter and its splits did not repeat). |

## Dashboard (current, 2026-11-29): the Bench Trust Gap

Name for the one idea: the **Bench Trust Gap**, the gap between who coaches trust in close games and who actually helps. The page speaks as the analytics staff to the coach (During the Game) and the general manager (After the Season).

One measure everywhere: leverage-weighted, opponent-adjusted lift per 12 minutes, 480-minute prior, 90% game-bootstrap range. Trust = share of a reserve's bench minutes at leverage >= 1.5 (top 12.5% of moments).

- **During the Game** (coach): pick when, score and opponent lineup; the page names the substitute the team did best with in that moment against the one the coach used most, tagged "Solid" or "Thin evidence" (minimum 15 minutes in 3 games).
- **After the Season** (GM): filters (part of season, entry reason, who else was on court, back-to-backs, regular substitutes only), league map of impact vs trust with four quadrants, team verdict, wins left on the bench, what-if slider, player drill-down and table.
- **Pop-ups:** "How to use this dashboard" and "How we know this holds up" (data checks, method, uncertainty, backtest, minutes-load check, tested-and-dropped ideas, limits including pace).

Current numbers (default view, 385 regular substitutes): trust vs impact correlation 0.07; 69 "play more", 107 "rethink" (median trust 11%).

| Check | Result |
|---|---|
| Backtest (label on games to 2026-01-17, test on the rest of the regular season, 245 reserves) | First-half metric predicts second-half impact (r 0.37); coaches' first-half trust does not (r -0.05). Close-game minutes later given to "play more" players: +1.1 per 12; to "rethink" players: -1.9 (90% range on the gap +1.5 to +4.6). Coaches still gave "rethink" players 2,712 close-game minutes vs 986 for "play more". A first-half number carries over at 92% of its size. |
| Minutes load | "Play more" players stayed positive in heavier-than-usual games (+1.9 per 12) and held up no worse than reserves in general. Says nothing about minutes far beyond what they played. |
| Points to wins | 1 win ≈ 38 points of season margin (fit on 30 teams, r 0.97); close-game minutes average leverage 2.0. |
| Wins left on the bench | Per team: move the "rethink" players' close-game minutes to "play more" players (or "trusted and helping" if none), never more than doubling a receiver's own close-game minutes, discounted by the 92% carry-over. Rough size, not a forecast. |
| What-if slider | Same formula for any two players on the team; warns when the move more than doubles the receiver's close-game minutes. |
| Plus-minus vs our measure | Raw plus-minus disagrees on help vs hurt for 145 of 385 reserves (rank corr 0.31). First-half plus-minus predicts our second-half number at 0.03 vs ours 0.37. Labeling by plus-minus shrinks the later close-game gap from +3.0 to +0.9 (range includes 0). Fair caveat: judged by raw later close-game score, both labelings do about the same (+1.2 vs +1.2), and neither predicts later raw plus-minus. |
| Robustness | Trust vs help 0.05-0.12 and ours-vs-coach prediction (0.37-0.40 vs -0.05-0.04) hold for stakes thresholds 1.25/1.5/2.0 and cutoffs 30/60/120 min. Close-game gap: 1.25/30min: gap +2.8 (+1.6 to +4.2); 1.25/60min: gap +2.3 (+0.9 to +3.4); 1.25/120min: gap +2.5 (+1.0 to +3.8); 1.5/30min: gap +3.0 (+1.5 to +4.6); 1.5/60min: gap +3.2 (+1.6 to +4.7); 1.5/120min: gap +3.0 (+1.4 to +4.7); 2.0/30min: gap +1.8 (-1.4 to +4.6); 2.0/60min: gap +2.0 (-1.3 to +5.0); 2.0/120min: gap +0.6 (-2.2 to +3.9); weak at 2.0 (only ~4% of minutes). |
| Teammate quality | Adjusting for the four teammates' on-court rating: rank corr 0.999, 3 of 385 change group, split-half 0.37 vs 0.37. Not folded in (no gain). |
| Ahead vs behind | A reserve's leading-minus-trailing gap repeats moderately (r 0.27, 260 reserves); added "We're ahead / behind" to the score picker. League benches: +1.7 trailing vs -2.6 leading. |
| Fatigue within a stint | No fade: minutes 4+ into a stint +0.3 per 12 vs earlier (range -0.1 to +0.8); median bench stint 4.3 min. |

## Sharpening pass (2026-11-30)

| Check | Result |
|---|---|
| Decision backtest in wins (`src/decision_value.py`) | Second-half replay with first-half labels: move "rethink" close-game minutes to the same team's "play more" reserves, never more than doubling the receivers' own minutes (642 of 2,712 minutes, 17 teams). At the observed gap (+3.0 per 12, 90% +1.6 to +4.6): ≈160 points, ≈8.5 wins league-wide (90% 4.6 to 13.3). Uncapped: ≈36 wins, not headlined. |
| Pace | Per 100 possessions vs per 12 minutes: rank corr 1.000, 100% same help/hurt call. Trust vs help: 0.08 in fast games, 0.05 in slow (median 95 poss/48). Fast vs slow impact agree at r 0.33 (340 reserves): no pace-specialist effect. |
| Win-probability card | During the Game takes the exact score and minutes left, maps them to the metric's bands (widening one step at a time if the team has too few minutes, and saying so), and converts the gap between the recommended and most-used substitute into win probability over a typical 4.3 minute bench stretch, using the local slope of the 2025-26 win-probability grid. |
| Design | Hero claim with four proof numbers, bordered cards, three tabs (During the game, After the season, How we know it holds up); styles in `src/ui_style.py`, modeled on the team's earlier crime-case dashboard. |


## Multi-season checks (2026-12-01, `python -m src.multi_season`)

Organizers now allow every supplied season (no external data). The dashboard still shows 2025-26 only.

**Win-probability model.** Same 2025-26 game states, lower is better:

| Model | Brier (all) | Brier (last 5 min, margin <= 5) | Worst decile calibration miss |
|---|---|---|---|
| 2025-26 only, 2-fold game cross-fit (current) | 0.1638 | 0.1625 | 2.3 pts |
| 2024-25 only | 0.1633 | 0.1640 | 2.3 pts |
| 2015-16 to 2024-25 (10 seasons) | 0.1628 | 0.1615 | 1.1 pts |
| 2002-03 to 2024-25 (23 seasons) | 0.1631 | 0.1616 | 2.6 pts |

Small gain. Switching the 2025-26 segments to the 10-season grid: leverage r = 0.98, the high-leverage (>= 1.5) flag agrees on 95% of minutes (12.5% vs 12.8% of minutes high-leverage). Kept the 2025-26 model so published numbers stay put.

**Season to season (same player, same team; labels on a whole season, regular substitutes, >= 30 matched minutes in 5 games).**

| Seasons | Reserves | Ours predicts next | Coach trust predicts next | Same quadrant (chance) | Next close-game gap play more - rethink (90%) |
|---|---|---|---|---|---|
| 2024-25 -> 2025-26 | 125 | 0.17 | -0.07 | 30% (26%) | -0.4 (-2.0 to +1.3) |
| 2023-24 -> 2024-25 | 139 | 0.16 | 0.13 | 30% (26%) | -1.5 (-3.1 to +0.1) |

Across any team (players who moved pooled): r 0.03 and 0.13. The metric is an in-season tool (first half -> second half r 0.37); it does not carry across a summer, and labels should be rebuilt each season. Section 10b of `docs/how_we_know_it_holds_up.md` (the tab was removed from the app on 2026-12-01).

Older files (before 2025-26) log a sub as one `type=sub` row with the post-sub lineup already stamped, and have no `end of game` row or away/home team columns. `src.cleaning` keeps snapshots as the lineup record (sub rows carry the previous snapshot), `src.validation` logs the snapshot/sub-field mismatches as warnings for those seasons only, and `--allow-incomplete` quarantines games missing boundaries. Accepted: 2024-25 1,293 of 1,321 games, 2023-24 1,297; points and seconds conserve in every accepted game.

**Do teams (coaches) repeat their bench allocation?** (`team_persistence` in `multi_season.json`; 30 teams, no coach data in the play-by-play so no same-coach split.)

| Team measure | 2023-24 -> 2024-25 | 2024-25 -> 2025-26 | Within-season odd/even games (23-24 / 24-25 / 25-26) |
|---|---|---|---|
| Trust tracks help (corr across the team's reserves) | 0.18 | 0.10 | 0.29 / 0.20 / 0.24 |
| Close-minute tilt toward better subs | 0.26 | 0.09 | 0.27 / 0.09 / 0.23 |
| Share of close bench minutes to "rethink" subs | 0.24 | 0.13 | 0.03 / 0.17 / -0.12 |

With 30 teams, r needs about 0.36 to be distinguishable from zero; none are, and the measures are noisy even within a season (about 10 reserves per team). So no team-level "this coach repeats the mistake" claim. What does recur is the league pattern: across all reserves, close-game trust barely tracks help in every season (r 0.08, 0.10, 0.07 for 2023-24, 2024-25, 2025-26; 385 reserves each). Not added to the dashboard.

**What about a sub does carry over?** (`python -m src.carryover`; regular substitutes, >= 30 matched minutes in 5 games, and >= 30 close-game minutes next season; player matched by name across teams.) Correlation with next season's close-game impact (and with next season's headline impact):

| Prior-season signal | 23-24 -> 24-25 (n 136) | 24-25 -> 25-26 (n 134) | 23-25 pooled -> 25-26 (n 150) |
|---|---|---|---|
| Headline impact | -0.02 (0.20) | -0.05 (0.07) | 0.07 (0.19) |
| Lift, all minutes unweighted | -0.11 (0.16) | -0.06 (0.04) | 0.02 (0.12) |
| Lift vs 3+ opposing starters | -0.02 (0.10) | -0.05 (-0.01) | -0.01 (0.03) |
| Raw offense vs team | -0.07 (-0.06) | 0.01 (0.05) | 0.07 (0.14) |
| Raw defense vs team | -0.06 (0.16) | 0.01 (0.03) | -0.08 (-0.05) |
| Raw plus-minus vs team | -0.09 (0.06) | 0.02 (0.06) | -0.01 (0.07) |
| Bench minutes (role size) | 0.03 (0.00) | -0.12 (-0.09) | -0.09 (-0.05) |
| Close-game impact itself | -0.03 (-0.09) | -0.03 (0.03) | 0.13 (0.14) |

None clears noise (about 0.17 needed at these n). Within a season, close-game impact repeats odd/even games at r 0.34 / 0.16 / 0.23 and headline impact at 0.34 / 0.30 / 0.33, so the signal is real but seasonal. No "players like him keep helping" claim; dashboard unchanged.
