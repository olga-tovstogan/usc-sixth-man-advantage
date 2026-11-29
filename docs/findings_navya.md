# Findings log (navya branch, 2025-26 only)

Numbers come from `python -m src.pipeline` and `python -m src.reliability`.

| Item | Finding |
|---|---|
| 1 | Olga's pipeline reused. Win-prob model refit on 2025-26 alone (2-fold game cross-fit): Brier 0.164 vs 0.163 with 10 seasons. |
| 2 | 91,404 stints with possessions (~96/game). All-bench units play at leverage 0.40; one-reserve units at 1.15. |
| 3 | Corr(impact, high-leverage minute share) = 0.12 across 464 reserves: trust barely tracks impact. 24 clearly underused, 33 clearly overtrusted. |
| 4 | Bench entries: 43% rest, 20% timeout, 13% garbage, 9% opponent run, 8% quarter start, 7% foul trouble. Foul-trouble entries are the weakest bench minutes (-1.0/12). |
| 5 | Opponent adjustment changes rankings little (r 0.998) because context matching absorbs most of it; raises split-half reliability 0.29 -> 0.33. |
| 6 | Median reserve has 39 matched high-leverage minutes. High-leverage lift: 120-min prior, 30-min cutoff (272 reserves). |
| 7 | Value vs the replaced player correlates 0.93 with lift; Denver reserves replacing Jokic rank lowest. |
| 8 | Replacement metric repeats poorly (split-half r 0.05-0.13 vs 0.33 for context lift), so it is a drill-down, not the headline. Clutch gap (high minus low leverage rate) is not a repeatable trait (r 0.03, 213 reserves); 39 of 284 reserves show a "significant" gap vs ~28 expected by chance. |
| 9 | Validation (on top of Olga's quarantine of 3 games and exact point/second conservation): every shooter, rebounder, turnover and FT player is in his team's on-court five (100%); 1,319/1,319 games have 5 distinct starters per side; every stint has 5 players; 82,456/82,456 sub exits paired, no self-swaps; max 6 PF; ~96 possessions/game; WP grid monotone in margin; scores never decrease. |
| 10 | Bench share of player-minutes 30% (HOU) to 44% (MEM). Most teams shorten the bench when it is close and late (median high-leverage tilt 0.96); SAS goes furthest (0.81), BKN leans on its bench most (1.12). Denver's bench is the league's worst (-10 per 100 reserve possessions); SAC (+2.5) and MIL (+2.1) best. |
| 13 | Team-relative trust (share vs own team's bench) barely changes the picture: corr with impact 0.13 (was 0.12). |
| 14 | Coach allocation score (corr of reserve impact with high-leverage share, per team): OKC, NYK, CHI +0.55, TOR +0.53, ORL +0.51; HOU -0.48, DEN -0.42, MIN -0.34. Teams that allocate better have better benches (r 0.30). Only 4-10 reserves per team, so read as directional. |
| 11 | Role consistency: a reserve's gap between unplanned (foul trouble, opponent run) and planned entries does not repeat across halves (r -0.05, 296 reserves). Lineup fit with specific starters does not repeat either (r 0.02, 1,313 pairs with 40+ min per half). One season supports one number per reserve, not split-by-split profiles. |
| 15 | Emergency-entry readiness: computed (entry_split.csv; e.g. Cam Spencer MEM +3.8, Jamir Watkins WAS +3.0 on unplanned entries) but item 11 shows the gap is noise, so show it only as context. |
| 16 | Sub pairing matrix: data in replacement_pairs.csv / lineup_fit.csv, but pair effects are not repeatable, so not recommended as a decision feature. |
| 12 | Hero page `pages/1_Bench_trust.py` (Streamlit multipage, next to Olga's app): trust vs impact quadrant scatter with filters (team, regular season/playoffs, staggered vs all-bench units, back-to-backs, entry reason, primary reserves only) and a half-court shot-map drill-down with a high-leverage toggle. Data: `python -m src.export_navya` -> deploy/2025-2026/navya. Default view: 385 primary reserves. |
