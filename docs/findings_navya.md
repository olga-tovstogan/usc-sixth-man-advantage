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
