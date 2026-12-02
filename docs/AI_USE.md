# AI tool disclosure

The competition allows and encourages AI tools and asks teams to disclose them. This is how we used them.

| Tool | Used by | What it did |
|---|---|---|
| Claude (Anthropic), via Claude Code | navya | Wrote and refactored most of the Python code (data pipeline, win-probability model, metric, tests, Streamlit dashboard), ran the analyses and checks, drafted documentation and dashboard wording, and reviewed the work against the case prompt and rulebook. |
| Claude (Anthropic) | team | Drafted the first version of the presentation slides. The team edited the deck and wrote and owns the final content. |

**How we kept control of the work**

- The team chose the question, the headline metric and what goes on the dashboard. AI suggestions were accepted only after we checked them.
- Every number on the dashboard is produced by code in this repository from the supplied 2025-26 play-by-play and can be rebuilt with the steps in the README. No AI tool supplied data or numbers.
- Results are covered by automated tests and data checks (`tests/`, `docs/validation.md`), and ideas that failed those checks were dropped and are listed as such.
- The team has reviewed the methods and can explain and defend them.
