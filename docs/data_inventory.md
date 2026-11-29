# Supplied data inventory

Only the user-provided `data-20261128T024817Z-1-001.zip` was inspected and extracted. Original bytes: **436,023,556**. SHA-256: `453836c3df7ba154f73af786b9a579affccb15258a22dd7362e64b9466b5dd78` (unchanged after extraction).

There are 24 outer members, all named `data/<season>_combined_stats.csv.zip`. Each contains exactly one `<season>_combined_stats.csv`. There are 24 tables, **14,269,728 records**, 435,950,762 bytes of nested ZIPs and **4,660,233,124 bytes** of CSVs. Sum of compressed outer members: 436,017,342 bytes. The outer archive offers almost no additional compression because its members are already ZIPs. Extraction retains nested archives and expands the CSVs under `data/raw/data/`.

| Season (filename prefix) | Outer compressed bytes | Nested ZIP bytes | CSV bytes | Records | Games |
|---|---:|---:|---:|---:|---:|
| 2002-2003 | 16,419,991 | 16,417,481 | 182,335,739 | 573,808 | 1,277 |
| 2003-2004 | 16,238,452 | 16,235,972 | 180,076,597 | 568,046 | 1,271 |
| 2004-2005 | 17,037,517 | 17,034,917 | 188,678,282 | 597,688 | 1,314 |
| 2005-2006 | 17,025,941 | 17,023,341 | 188,041,510 | 594,189 | 1,319 |
| 2006-2007 | 17,038,635 | 17,036,035 | 187,559,546 | 592,228 | 1,309 |
| 2007-2008 | 17,044,410 | 17,041,805 | 186,258,882 | 589,286 | 1,316 |
| 2008-2009 | 16,893,172 | 16,890,592 | 183,513,997 | 584,306 | 1,315 |
| 2009-2010 | 17,023,976 | 17,021,376 | 185,195,614 | 587,139 | 1,312 |
| 2010-2011 | 17,543,840 | 17,541,160 | 184,912,273 | 587,175 | 1,311 |
| 2011-2012 | 14,303,387 | 14,301,202 | 150,888,364 | 477,499 | 1,074 |
| 2012-2013 | 17,611,523 | 17,608,833 | 185,828,573 | 586,028 | 1,314 |
| 2013-2014 | 18,013,959 | 18,011,209 | 191,246,574 | 599,673 | 1,319 |
| 2014-2015 | 18,000,365 | 17,997,615 | 191,533,655 | 600,600 | 1,311 |
| 2015-2016 | 18,492,697 | 18,489,872 | 196,330,834 | 608,038 | 1,319 |
| 2016-2017 | 18,473,168 | 18,470,348 | 196,805,983 | 603,507 | 1,309 |
| 2017-2018 | 18,445,245 | 18,442,430 | 193,916,519 | 599,347 | 1,312 |
| 2018-2019 | 19,353,536 | 19,350,581 | 203,563,063 | 621,523 | 1,312 |
| 2019-2020 | 17,004,224 | 17,001,629 | 181,940,668 | 543,098 | 1,143 |
| 2020-2021 | 16,963,657 | 16,961,067 | 178,271,072 | 541,348 | 1,171 |
| 2021-2022 | 19,184,586 | 19,181,656 | 202,310,381 | 612,901 | 1,323 |
| 2022-2023 | 19,296,199 | 19,293,254 | 203,099,534 | 615,459 | 1,320 |
| 2023-2024 | 19,230,640 | 19,227,705 | 204,945,556 | 607,408 | 1,319 |
| 2024-2025 | 19,521,748 | 19,518,768 | 208,533,042 | 617,280 | 1,321 |
| 2025-2026 | 29,856,474 | 29,851,914 | 304,446,866 | 762,154 | 1,322 |

Record counts include malformed records. The 2016-2017 CSV has 402 records with the wrong number of fields; its game count excludes those records. All other CSVs have consistent widths. Historical seasons are inventoried only, not compared in the initial dashboard.

## Schema

The 2002-2003 through 2024-2025 tables have 44 columns:

```text
game_id,data_set,date,a1,a2,a3,a4,a5,h1,h2,h3,h4,h5,period,away_score,
home_score,remaining_time,elapsed,play_length,play_id,team,event_type,
assist,away,home,block,entered,left,num,opponent,outof,player,points,
possession,reason,result,steal,type,shot_distance,original_x,original_y,
converted_x,converted_y,description
```

The selected 2025-2026 table has 53 columns. It removes `converted_x,converted_y` and adds `away_team,home_team,team_possession,time_actual,qualifiers1,qualifiers2,qualifiers3,qualifiers4,area,area_detail,official`. Full selected-season inferred types and missingness are generated in the local `profile.json`.

## Security and data concerns

- Both ZIP layers were checked: no traversal, absolute paths, symbolic links, encryption, executable members, or credential-looking filenames. CSV content is treated as data, never executed.
- Raw files and all derived event/player records remain ignored by Git. Archive extraction never overwrites existing raw files.
- Latest dates mix ISO and M/D/YYYY formats. Game IDs mix eight and ten digits; pad to ten only after checking for collisions. Names in lineup fields have no universal player ID; event actors often use `numeric_id/Name`.
- `possession` is a jump-ball recipient field, not a possession counter. `team_possession` is a team label, not a reliable counted-possession identifier.
- Latest substitution transactions have separate exit and entry rows. Intermediate incomplete lineups are expected. Scoring can occur before and after substitutions at the same clock, so row order must be retained.
- Latest `(game_id,play_id)` pairs repeat for 199 distinct records. There are no exact duplicate records. Do not deduplicate on play ID.
- Initial inspection found a clock reversal in `0022500449`, an invalid duplicate-player lineup in `0022500508`, and an incomplete non-substitution lineup in `0022501105`. Reproducible validation may identify additional exclusions; consult generated validation output.

## Season selection

The user explicitly selected the most recent complete supplied season, with 2024-2025 as fallback. The 2025-2026 table spans **2025-10-21 through 2026-06-13**. All **1,322** games have first-period opening and end-of-game boundaries. There are 1,262 regulation games, 51 one-overtime games, and nine two-overtime games. Supplied categories contain 1,164 regular-season, 67 in-season-tournament, six play-in and 85 playoff games.

This is internal coverage evidence, not independent verification against an external schedule. No external schedule was acquired. Isolated malformed events do not imply a truncated season; affected games are excluded from analysis rather than repaired by guessing. The pipeline validates coverage each run and takes `--season`; the dashboard loads one season only.
