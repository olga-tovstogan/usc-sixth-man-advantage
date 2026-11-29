# Non-fan test (2 minutes, 3 questions)

Goal: check that someone who knows nothing about basketball can use the Bench trust page and explain what it says. Run it with one or two friends who don't follow the NBA.

## Setup (30 seconds)

1. Open http://localhost:8501/Bench_trust with the **Denver Nuggets** already chosen: http://localhost:8501/Bench_trust?team=DEN
2. Say only this: *"This is a tool for basketball coaches. Take two minutes to look around, then I'll ask you three questions."*
3. Don't explain anything, point at the screen, or answer questions while they look. Note where they click and where they pause.

## The three questions (90 seconds)

Ask them out loud, one at a time, without the page in front of them if possible.

1. **"If you were Denver's coach in a close game, who would you send in, and how sure is the page about it?"**
   - Pass: names the recommended player (Tim Hardaway Jr. in the default view) *and* mentions the evidence tag ("solid" or "thin").
   - Partial: names the player but not how sure.
2. **"What problem is this page saying coaches have?"**
   - Pass: some version of "coaches give close-game minutes to the wrong bench players" or "who coaches trust doesn't match who helps".
3. **"On the dot chart, what would make a player look like someone the coach should use more?"**
   - Pass: "high up (team does better with them) but on the left (rarely used in close games)", or points to the blue corner.

## Score it

| Tester | Q1 | Q2 | Q3 | Where they got stuck | Words they used that we don't |
|---|---|---|---|---|---|
| 1 |  |  |  |  |  |
| 2 |  |  |  |  |  |

- **3 of 3 passes:** the page works for non-fans.
- **Q1 fails:** the During the Game tab or the recommendation wording needs work.
- **Q2 fails:** the problem statement at the top of After the Season isn't landing.
- **Q3 fails:** the chart's axis key or corner labels need work.

Write down the exact words testers use for things (for example "how much the team wins by with them"). Those are the words the page should use.
