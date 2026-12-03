# How we know it holds up

Reference copy of the dashboard tab of the same name, removed from the app on 2026-12-01 (navya). Content and numbers are exactly as the app rendered them from `deploy/2025-2026/navya/` at commit 6b7e3eb; the code that rendered it is in that commit (`pages/1_Bench_trust.py`, `holds_up()` and `proof_numbers()`). More detail: `docs/findings_navya.md`.

## The proof in four numbers

Our measure, built only from the first half of the season, predicted who would help in the second half (**r = 0.37**); the coaches' own close-game trust did not (**r = -0.05**).

- **≈8.5 wins** second half of 2025-26, summed over 17 teams (≈0.5 per team) (90% range 4.6 to 13.3, moving only 642 close-game minutes; close game = stakes 1.5+ (at 2.0+ the range includes zero))

- **+3.0** points per quarter: 'play more' vs 'rethink' subs in later close games (90% range +1.6 to +4.6, on games the labels never saw)

- **2.7×** more close-game minutes still went to 'rethink' subs (second half of 2025-26)

- **1,319** of 1,322 games rebuilt and verified (every point and second reconciles)

#### 1. The data

Only the official play-by-play supplied by the organizers. Everything you see is 2025-26; the earlier supplied seasons are used only for the cross-season checks in section 10b. No outside data. **1,319 of 1,322 games** pass every check; the other 3 are set aside rather than guessed at (lineups or game clocks that could not be rebuilt reliably).

#### 2. Checks we run on every game

- Every stretch of play has exactly 5 players per team (100%), and every game has 5 different starters per side (1,319 of 1,319).
- Every substitution pairs a player leaving with a player entering (82,456 of 82,456), with no one swapped for themselves.
- Every shooter, rebounder, free-throw shooter and player who lost the ball was actually on the court (100%).
- Scores never go down (0 rows where they do).
- Points and minutes add up exactly: rebuilding the game stretch by stretch reproduces every point and every second.
- The chance of winning always rises with a bigger lead.

#### 3. How the numbers are made

- A player is compared with **their own team** in the **same situation** (same score gap, same time left, similar opponent lineup), using other games.
- Results are **adjusted for how strong the opponent was**.
- **Minutes that decide games count most**, using a win-probability model built from this season only. It predicts results well: accuracy score 0.164 against 0.247 for a guess that ignores the score and clock (lower is better), tested on 2025-26 games it did not learn from. We also trained it on the 10 earlier supplied seasons: accuracy improves only slightly (0.1638 to 0.1628; in the last 5 minutes of close games 0.1625 to 0.1615), and which moments count as high-stakes barely changes, so we kept the 2025-26 model.

#### 4. How sure we are

- **Patterns, not proof.** You choose who plays for reasons we can't see in the data (health, practice, matchups), so a player's number can reflect their teammates or opponents.
- **Moderately stable.** A player's number in one half of the season loosely predicts the other half (correlation 0.33 on a 0-to-1 scale). Use a colored dot as a reason to pull the film, not as a final verdict.
- **Likely ranges.** Each number comes with a 90% range from resampling whole games. Of 464 substitutes with enough minutes, **119** have a range entirely above or below zero (46 above, 73 below); for the rest we can't rule out "no effect".
- **Small samples are pulled toward zero.** Players need at least 30 minutes over 5 games to appear, and low-minute numbers are shrunk toward zero (the amount of shrinking, 480 minutes, is the one that best predicted the second half of the season from the first).

#### 5. How we tested it within 2025-26

We split the 2025-26 season in two. Using only the first half, we sorted your substitutes into "play more" and "rethink". Then we checked the second half of the same season, which that sorting had never seen. No other seasons and no outside data were used.
- **In close games, "play more" players helped their team** by about 1 point per quarter (12 minutes), and **"rethink" players hurt it** by about 2 points per quarter. That is a swing of about 3 points per quarter, very unlikely to be chance (our 90% range is +1.5 to +4.6).
- **Coaches still gave the "rethink" group almost 3 times the close-game minutes** (2,712 against 986).
- **Our first-half number predicted the second half; coaches' trust did not** (correlation 0.37 vs -0.05).
- About 92% of a player's first-half number carried into the second half, so we shrink the wins estimates by that much.

#### 5b. What closing the gap was worth, replayed on the second half

Each team keeps its own first-half labels. In the second half (603 games), we move its "rethink" substitutes' close-game minutes to its own "play more" substitutes, **never more than doubling what those players actually played**. That is only 642 of the 2,712 close-game minutes coaches gave "rethink" players, across 17 teams.
- Valued at the observed second-half gap (+3.0 points per quarter, 90% range +1.6 to +4.6), that is about **160 points, or ≈8.5 wins league-wide** (range 4.6 to 13.3).
- Points become wins through the stakes of those minutes (close-game minutes average 2.0× a typical moment) and this season's points-to-wins rate (38 points ≈ 1 win).
- Moving every "rethink" minute would be ≈36 wins, but that asks players to go far past minutes they have shown they can handle, so we don't headline it.
- This is a replay of what the observed results imply, not a forecast: coaches may have had reasons (health, matchups) that the play-by-play doesn't show.

#### 5c. Pace: does team speed change the answer?

The headline is per quarter (12 minutes). Because each player is compared with **his own team in the same moments**, a fast team's baseline is already fast. We checked that directly with estimated possessions (shots - offensive rebounds + turnovers + 0.44 × free throws; about 95 per 48 minutes):
- **Per 100 possessions instead of per quarter**, the ranking of 385 substitutes is unchanged (rank correlation 1.000; 100% keep the same help/hurt call).
- **The trust gap holds in fast and slow games** (split at 95 possessions per 48): trust vs help 0.08 in fast games, 0.05 in slow games. Coaches' trust barely tracks help either way.
- A substitute's fast-game and slow-game numbers agree about as well as two halves of the season do (0.33 across 340 players), so we see no separate "pace specialist" effect to recommend on.

#### 6. Do "play more" players hold up with more minutes?

In games where they played more than usual, "play more" players were still positive (+1.9 per quarter), and they held up no worse than substitutes in general (each group did +2.1 and +2.1 better in heavier games). Coaches play people more when things go well, so this can't tell us how anyone would do with far more minutes than they have had. The what-if slider warns past that point.

#### 7. Why not just use plus-minus?

Plus-minus (the team's score while a player is on the court, with no context) is the number in every box score. It disagrees with ours on whether a substitute helps or hurts for **145 of 385** substitutes.
- **Predicting later games.** First-half plus-minus barely predicts our second-half number (0.03); our first-half number does (0.37).
- **Close-game minutes.** Labeling "play more" and "rethink" players with plus-minus instead of our measure, the later close-game gap shrinks from +3.0 to +0.9 points per quarter, and its range includes zero.
- **To be fair to plus-minus:** judged only by the raw score in later close-game minutes, both labelings do about the same (+1.2 vs +1.2), and neither first-half number predicts later raw plus-minus. Raw scores swing with teammates and opponents, which is exactly what our measure strips out.

#### 8. Does it depend on our choices?

We reran the main finding and the backtest with stricter and looser definitions of a close-game moment, and with higher minutes cutoffs.

| Close-game moments | Minimum to appear | Trust vs help | Predicts later: ours vs coach trust | Later close-game gap (90% range) |
|---|---|---|---|---|
| Looser (stakes ≥ 1.25) | 30 min, 5 games | 0.05 | 0.37 vs -0.05 | +2.8 (+1.6 to +4.2) |
| Looser (stakes ≥ 1.25) | 60 min, 10 games | 0.07 | 0.38 vs -0.04 | +2.3 (+0.9 to +3.4) |
| Looser (stakes ≥ 1.25) | 120 min, 15 games | 0.10 | 0.40 vs -0.00 | +2.5 (+1.0 to +3.8) |
| Ours (stakes ≥ 1.5) | 30 min, 5 games | 0.07 | 0.37 vs -0.05 | +3.0 (+1.5 to +4.6) |
| Ours (stakes ≥ 1.5) | 60 min, 10 games | 0.09 | 0.38 vs -0.03 | +3.2 (+1.6 to +4.7) |
| Ours (stakes ≥ 1.5) | 120 min, 15 games | 0.11 | 0.40 vs 0.01 | +3.0 (+1.4 to +4.7) |
| Stricter (stakes ≥ 2.0) | 30 min, 5 games | 0.08 | 0.37 vs -0.01 | +1.8 (-1.4 to +4.6) |
| Stricter (stakes ≥ 2.0) | 60 min, 10 games | 0.12 | 0.38 vs 0.01 | +2.0 (-1.3 to +5.0) |
| Stricter (stakes ≥ 2.0) | 120 min, 15 games | 0.11 | 0.40 vs 0.04 | +0.6 (-2.2 to +3.9) |

The main finding (trust barely tracks help) and the backtest (our number predicts later games, coach trust doesn't) hold everywhere. The close-game gap holds for our definition and the looser one; with the strictest definition there are too few later close-game minutes, and its range includes zero.

#### 9. Other context we checked

- **Teammate quality.** Adjusting each stretch for how good the four teammates were barely moves anything: rankings correlate 0.999 with ours, 3 of 385 players change group, and stability is unchanged (0.37 vs 0.37). Comparing each player with their own team in the same moments already handles most of it, so we kept the simpler number.
- **Protecting a lead vs chasing one.** A player's gap between minutes when you're ahead and minutes when you're behind repeats moderately (0.27 across 260 substitutes), so the Pregame card gives separate picks for up big, close and down (inside 5 points either way, ahead and behind are pooled). Across the league, benches do better when trailing (+1.7 per quarter) than when leading (-2.6).
- **Tiring within a stretch.** We see no sign that substitutes fade the longer they stay on: minutes 4 or more into a stretch go +0.3 per quarter compared with earlier minutes (range -0.1 to +0.8). A typical bench stretch lasts 4 minutes.

#### 10. What we tested and dropped

These ideas sound useful but **do not repeat** from one half of the season to the other, so they are shown as context only, never as the headline:
- **"Clutch" players** (better only in close games): correlation 0.03 across 213 substitutes.
- **Better when entering unexpectedly** (foul trouble, opponent run): -0.05 across 295 substitutes.
- **Fit with a specific starter**: 0.02 across 1,313 pairs.
- **Compared with the player they replaced**: also repeats poorly, so it is not shown.

#### 10b. Does it carry over to the next season?

We rebuilt the two previous supplied seasons the same way and labeled each substitute on a whole season, then checked the next season (same player, same team):

| Seasons | Substitutes | Predicts next season: ours | Coach trust | Same label next season | Next-season close-game gap, "play more" minus "rethink" (90% range) |
|---|---|---|---|---|---|
| 2024-25 to 2025-26 | 125 | 0.17 | -0.07 | 30% (26% by chance) | -0.4 (-2.0 to +1.3) |
| 2023-24 to 2024-25 | 139 | 0.16 | 0.13 | 30% (26% by chance) | -1.5 (-3.1 to +0.1) |

**It mostly does not.** Within a season, our number predicts later games (section 5); across seasons it barely does, labels repeat about as often as chance, and last season's "play more" group did no better in this season's close games. Roles, teammates and health change over a summer, and players who looked good regress toward average. So the dashboard is a **this-season tool**: use it to set rotations during the season it was built on, and rebuild it each season rather than carrying labels forward.

**What does repeat is the problem itself.** In every season we rebuilt, coaches' close-game trust barely tracked who actually helped (correlation 0.08 in 2023-24, 0.10 in 2024-25, 0.07 in 2025-26, about 385 substitutes each). The players change; the blind spot doesn't. (We also checked whether specific teams repeat it year to year; they don't, reliably.)

#### 11. Limits

- Labels are for this season only: section 10b shows they don't carry over to the next season, so re-run the dashboard each season (and refresh it during the season).
- Why a substitute came in (rest, timeout, foul trouble) is inferred from the play-by-play, not recorded.
- No player-tracking or video data: we see who was on the court and the score, not how they played.
- Pace uses estimated possessions (the play-by-play has no official count); section 5c shows the results don't depend on it.
- Wins estimates turn points into wins with one league-wide rate fitted on this season's 30 teams (38 points of season margin ≈ 1 win), so treat them as rough sizes, not forecasts.

#### Technical definitions (for your analytics staff)

Data: official 2025-26 NBA play-by-play only. **Impact** = points of margin per 12 bench minutes above the same team's lineups in the same score, clock and opponent-starter situation from other games, adjusted for opponent strength, each minute weighted by win-probability leverage, and shrunk toward 0 with a 480-minute prior. **Trust** = share of a reserve's bench minutes in the top 12.5% highest-leverage moments (leverage ≥ 1.5). Minimum 30 matched minutes in 5 games. Quadrant split: impact 0 and the median trust share. **During the Game** uses the same opponent-adjusted, stakes-weighted lift through src.metrics.summarize, restricted to the chosen quarter band, score band and opponent-starter band: 480-minute prior, 90% game-bootstrap range, at least 15 matched minutes in 3 games. It differs from the season view only because it uses one moment's minutes.

## Uncertainty we track but no longer show in the app (removed 2026-12-01)

navya asked to keep the dashboard plain for coaches and GMs, so these ranges came off the screen. They are still computed the same way, and they still decide the plain-language labels the app shows.

**1. Team headline, "≈X wins lost to the Bench Trust Gap".** The 90% range scales the estimate by the backtest's second-half gap range (play more minus rethink, +1.6 to +4.6 against +3.0 points per quarter), so every team's range is about 0.54× to 1.56× its estimate. League-wide: ≈8.5 wins, 90% range 4.6 to 13.3. Per team (2025-26, regular substitutes, whole season; ranges computed from the rounded estimate):

| Team | Wins lost (estimate) | 90% range | Close-game minutes moved |
|---|---|---|---|
| Atlanta Hawks (ATL) | 0.3 | 0.2 to 0.5 | 29 |
| Brooklyn Nets (BKN) | 0.1 | 0.1 to 0.2 | 36 |
| Boston Celtics (BOS) | 0.9 | 0.5 to 1.4 | 135 |
| Charlotte Hornets (CHA) | 1.1 | 0.6 to 1.7 | 192 |
| Chicago Bulls (CHI) | 0.9 | 0.5 to 1.4 | 70 |
| Cleveland Cavaliers (CLE) | 0.1 | 0.1 to 0.2 | 12 |
| Dallas Mavericks (DAL) | 0.2 | 0.1 to 0.3 | 41 |
| Denver Nuggets (DEN) | 0.5 | 0.3 to 0.8 | 21 |
| Detroit Pistons (DET) | 0.6 | 0.3 to 0.9 | 44 |
| Golden State Warriors (GSW) | 1.6 | 0.9 to 2.5 | 173 |
| Houston Rockets (HOU) | 0.3 | 0.2 to 0.5 | 29 |
| Indiana Pacers (IND) | 0.4 | 0.2 to 0.6 | 73 |
| LA Clippers (LAC) | 0.0 | 0.0 to 0.0 | 1 |
| Los Angeles Lakers (LAL) | 0.1 | 0.1 to 0.2 | 29 |
| Memphis Grizzlies (MEM) | 0.0 | 0.0 to 0.0 | 0 |
| Miami Heat (MIA) | 0.8 | 0.4 to 1.2 | 72 |
| Milwaukee Bucks (MIL) | 0.0 | 0.0 to 0.0 | 0 |
| Minnesota Timberwolves (MIN) | 0.7 | 0.4 to 1.1 | 91 |
| New Orleans Pelicans (NOP) | 0.9 | 0.5 to 1.4 | 91 |
| New York Knicks (NYK) | 0.3 | 0.2 to 0.5 | 47 |
| Oklahoma City Thunder (OKC) | 1.5 | 0.8 to 2.3 | 296 |
| Orlando Magic (ORL) | 1.4 | 0.8 to 2.2 | 171 |
| Philadelphia 76ers (PHI) | 0.0 | 0.0 to 0.0 | 9 |
| Phoenix Suns (PHX) | 0.2 | 0.1 to 0.3 | 54 |
| Portland Trail Blazers (POR) | 0.5 | 0.3 to 0.8 | 62 |
| Sacramento Kings (SAC) | 0.1 | 0.1 to 0.2 | 29 |
| San Antonio Spurs (SAS) | 0.1 | 0.1 to 0.2 | 10 |
| Toronto Raptors (TOR) | 0.5 | 0.3 to 0.8 | 108 |
| Utah Jazz (UTA) | 0.1 | 0.1 to 0.2 | 22 |
| Washington Wizards (WAS) | 0.2 | 0.1 to 0.3 | 94 |

**2. During the game, "Best fit for this moment".** Each substitute's number in a moment comes with a 90% range from resampling whole games (300 bootstrap draws of whole games, 480-minute shrinkage prior). The app used to show:
- under the win-chance number: a 90% range for the win-chance gain, from the two players' ranges combined as if independent (half-widths added in quadrature) and passed through the same win-probability model;
- a gray range line behind each dot in "Every option in this spot", with the low and high ends in the tooltip;
- the sentences "The whole 90% range is above zero" / "The 90% range crosses zero: a lean, not a lock."

What stays in the app: the **Solid evidence** tag still means the best option's whole 90% range is above zero and its edge is at least 0.5 points per quarter; **Thin evidence** means the edge is at least 0.5 but the range crosses zero (now worded "a lean, not a lock: results here have been mixed"). Under 0.5 the app says there is no clear best substitute.

**3. After the season, recommended moves ("Play X more: about N wins").** Each move's wins had a 90% range using the same 0.54× to 1.56× scaling. The Solid/Thin evidence tag stays and still uses the player's season-long range (whole range above zero = Solid).

## Cut from the app after the coach review (2026-12-01)

These were removed to keep the app usable during a timeout. Nothing about the numbers changed.

**During the game.**
- *How the win-chance number works.* The gap between two substitutes (points per quarter, the same measure as the season view) times the next 4 minutes (a typical bench stretch), valued at what one point is worth at that exact score and time, from a win-probability model fit on 2025-26 games. The card now shows only the win-chance number and who it is compared with.
- *One voice with the season view.* A substitute flagged "Rethink close-game minutes" for the season is never named "Best fit" for a moment. If the top player in a moment is flagged, the card picks the best unflagged option with an edge of 0.5+ points per quarter, or says there is no clear pick, and adds one line naming the flagged player.
- *"Every option in this spot" chart* (one dot per substitute, points per quarter). Replaced by an "Also good here" line with up to two more options, shown only when 3+ substitutes qualify.
- *"Why him".* The all-season offense/defense split now appears as a few words in the card's reason ("mostly on defense") and in the player card.
- *Extra card text:* the minutes window, the points equivalent, the team's current win chance and the season-view label.
- New: *Tested in close games?* Each suggested substitute shows their close-game minutes this season (stakes 1.5+). Under 30 minutes is flagged "Untested".

**After the season.**
- *The second "wins lost" tile.* The headline now appears once, at the top. The bench summary explains why the moved minutes are fewer than the minutes going to weaker substitutes: we never more than double what the better options have actually played in close games.
- *What-if slider* now starts at that same safe amount (the smaller of the two players' close-game minutes), not half the first player's minutes.
- *Moves worth under 0.1 wins* are hidden. Only the top 3 trade targets are shown.
- *"Narrow the season" filters:* part of the season (regular season / playoffs), why the substitute came in (rest, quarter start, timeout, opponent run, foul trouble, garbage time), who else was on the court (only substitutes / mixed with starters), rest (second game in two nights / rested), and the "only regular substitutes" toggle (now always on). The exports still carry these columns, so they can come back.
- New: *Last 15 games* (each team's last 15 games by game id; the export has no dates, so the NBA Cup final sorts first and never counts as recent).

**Header.** Removed "USC Sports Analytics · Sixth Man Advantage · NBA 2025-26 play-by-play" (now "NBA 2025-26") and "Supplied 2025-26 play-by-play only · no outside data". The data rules are in section 1.

**Pregame card (new tab).** Top 3 substitutes in close games (stakes 1.5+) when ahead and when behind, ranked on the in-game measure (at least 15 minutes over 3 games), with season-flagged players left out; "Hold back" lists the team's "Rethink" players by close-game minutes. Downloadable as a text file to print.

## Foul trouble and runs/timeouts (added 2026-12-01)

Both use the substitution reason tags from `src/sub_reasons.py`: *foul trouble* = the starter who left was at or over the foul limit for the period; *opponent run* = the other team outscored yours by 6+ over the previous 3 game minutes; *timeout* = the change came out of a timeout. Each bench stint carries the reason its reserve came in.

**What foul trouble costs you (After the season, under "More").** For each team, the stints of substitutes who came in for a starter in foul trouble: total minutes, and the team's points per quarter vs similar moments, on the same shrunk, leverage-weighted, opponent-adjusted measure as the rest of the app (12 × leverage-weighted excess points / (leverage-weighted minutes + 480)). Wins = points per quarter × minutes / 12 × 0.0266 wins per point of season differential (fitted on the 30 teams). The rank is among all 30 teams. League-wide these are the weakest bench minutes (median team about −0.6 per quarter). Shown for the whole season only; 15 games are too few. Outside research on the same question (Walco 2018 estimates the "sit a starter with two fouls" habit costs about 0.6 wins per team-season) is context for the pitch, not data in the app. The advice line is a rule of thumb: −0.5 or worse = "consider leaving a starter with fouls in longer"; 0 or better = "costs little".

**Runs and timeouts (After the season, under "More").** One line per team: the same measure for substitutes sent in during an opponent run and out of a timeout, next to the median team (runs about +0.2, timeouts about −0.4 per quarter). Orange at −0.5 or worse. It describes this team's habit; it is not tied to the moment chosen above, and like other split views it is not shown to repeat across halves of the season (section 10). Outside research (subbing during a run or at a TV timeout tends to cost the team with momentum) motivates the flag but isn't used in the numbers.

**Win-chance comparison.** The in-game card compares the pick with the most-used substitute when the pick did better than them in that spot, else with the next substitute below the pick, so the number never reads negative for the recommended player.

**Demo defaults.** The app opens on Boston, 9 minutes left, down 4 (Sam Hauser, Solid evidence).

## Game replay: how it works and what it does not claim

(Removed from the app's replay tab on 2026-12-02 to keep it short; kept here for reviewers. Full method in `docs/game_replay.md`.)

- **Games:** the 40 closest finishes of 2025-26 (final margin 5 or less), ranked by 4th-quarter win-chance swing, lead changes and overtime.
- **Win chance** comes from the score-and-clock model fit on 2025-26 games. It knows only score and time left, not who is playing.
- **Bench calls:** every time a reserve checked in, except in garbage time. Starters returning from rest are not counted.
- **Our pick** uses the same measure as the *During the game* card, built **without the replayed game**: the team's record with each reserve in this kind of moment (time, score, opponent lineup) over the rest of the season. Only reserves on the bench at that moment count. Gaps under 0.5 points per quarter are ties. A player the season view says to rethink is never our pick, and sending one in never counts as a match.
- **Win-chance difference** is a model estimate: the points-per-quarter gap over one typical 4.3-minute stint, turned into win chance at that score and time. It shows the size of the decision, not proof that a different player would have changed the result.

