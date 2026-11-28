"""Streamlit interface; all calculations live in the analytical modules."""

import json
import os
from pathlib import Path
import re

import pandas as pd
import streamlit as st

from src.visualization import bench_comparison


PROJECT_ROOT = Path(__file__).resolve().parents[1]
REQUIRED_SEGMENT_COLUMNS = {
    "segment_id", "game_id", "date", "data_set", "team", "opponent", "period",
    "start_remaining_seconds", "duration_seconds", "entry_margin", "net_points",
    "lineup", "opponent_lineup", "bench_players", "opponent_starters",
}


@st.cache_data(show_spinner=False)
def load_segments(path: str, fingerprint: tuple[int, int]) -> pd.DataFrame:
    """Cache a generated file only until its size or modification time changes."""
    del fingerprint
    data = pd.read_csv(path, dtype={"game_id": "string", "segment_id": "string"})
    missing = REQUIRED_SEGMENT_COLUMNS - set(data.columns)
    if missing:
        raise ValueError("Processed segments are missing columns: " + ", ".join(sorted(missing)))
    if data.empty:
        raise ValueError("The pipeline produced no valid lineup segments.")
    return data


@st.cache_data(show_spinner=False)
def score_team(path: str, fingerprint: tuple[int, int], team: str) -> pd.DataFrame:
    from src.metrics import score_segments

    data = load_segments(path, fingerprint)
    return score_segments(data.loc[data["team"].eq(team)].copy())


def read_report(path: Path) -> dict:
    if not path.exists():
        return {}
    result = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(result, dict):
        raise ValueError(f"{path.name} must contain a JSON object.")
    return result


def _style() -> None:
    st.markdown(
        """<style>
        .stApp {background: #FBFAF7; color: #26211D;}
        [data-testid="stSidebar"] {background: #F0EDE6;}
        .block-container {padding-top: 2.1rem; max-width: 1320px;}
        h1 {font-size: 2.65rem !important; letter-spacing: -0.04em; color: #720C27;}
        h2 {letter-spacing: -0.025em;}
        .eyebrow {color: #8A1633; font-size: .78rem; letter-spacing: .16em; font-weight: 700;}
        .decision-question {font-size: 1.28rem; color: #433C34; margin: -.5rem 0 1rem;}
        [data-testid="stMetric"] {background: #FFF; border-top: 3px solid #C4993D;
          border-radius: 6px; padding: .8rem 1rem;}
        [data-testid="stMetricLabel"] {color: #6B6257;}
        </style>""",
        unsafe_allow_html=True,
    )


def _methodology(prior_minutes: int) -> None:
    with st.expander("How to interpret this decision tool"):
        st.markdown(
            f"""**Plain English.** For each reserve's lineup segment, compare the team's scoring margin
with its own other-game, player-off-court segments in the same competition stage, period/time band,
entry score-margin band, and opponent starter-load band. Add those differences, then scale to 12 minutes.
The displayed estimate uses a **{prior_minutes}-minute neutral prior** to temper small samples.

**Exact metric.** For matched segment *j*, let *mⱼ* be minutes, *Nⱼ* be net points, and *bⱼ* be
the benchmark's net points per minute. The displayed lift is
**12 × Σ(Nⱼ − bⱼmⱼ) / (Σmⱼ + {prior_minutes})**.
The unshrunk estimate divides by Σmⱼ. Each benchmark requires at least 10 minutes across 3 other games.
Unmatched exposure is excluded from the metric and remains visible in coverage.

**Who counts as a reserve?** A player absent from that game's opening lineup. A starter returning
after rest is not relabeled a reserve. Multiple reserves may share a segment and its team outcome.

**Read the interval carefully.** Lines show a descriptive 90% game-cluster bootstrap interval using
300 resamples and fixed benchmarks. They do not cover all benchmark uncertainty, confounding, or
multiple-player comparisons. An interval crossing zero is weak evidence of a difference.

**What the filters do.** Filters select the reserve's exposure. Benchmarks remain drawn from the
full selected team-season within the matching cells; opponent, game, and player filters do not refit them.

**Limitations.** This is an observational rotation-fit measure, not causal player impact. Teammates,
opponent quality, coach selection, and unmeasured factors can explain differences. Starter count is
partial opponent-lineup context, not a strength rating. Actual opponent lineups are available in the
audit. Possession-based pace is **unavailable**; shots plus turnovers per minute is an activity proxy only.
No external basketball data is used.

**Game stakes.** With "Weight by game stakes" on, each minute counts in proportion to its leverage: how far
one possession could move win probability at that score margin and time (1 = a typical moment, a tie in the
final minute is about 6). Win probability comes from a score-and-clock model trained on the supplied 2015-16
to 2024-25 seasons and checked out of sample on this season. It has no possession, foul or team-strength
inputs, and stakes weighting is a modeling choice, not an observed quantity.

**Use in practice.** Shortlist a reserve for film review and a controlled rotation experiment; do not
treat a rank as a guaranteed scoring gain. The prior is transparent and selectable, not fitted or validated
as an optimal tuning parameter."""
        )


def _quality(coverage: dict, validation: dict) -> None:
    with st.expander("Supplied-data coverage and validation"):
        if coverage:
            st.write(
                f"Supplied season: {coverage.get('games', 'unavailable')} games; "
                f"{coverage.get('date_min', 'unavailable')} to {coverage.get('date_max', 'unavailable')}."
            )
            st.caption("Completeness is checked within the supplied files. No external schedule was consulted.")
        if validation:
            st.write(
                f"Accepted games: {validation.get('games_accepted', 'unavailable')}. "
                f"Quarantined games: {validation.get('games_quarantined', 'unavailable')}."
            )
            st.json(validation, expanded=False)
        if not coverage or not validation:
            st.warning("One or more pipeline reports are unavailable. Re-run the complete pipeline.")


def _audit(scored: pd.DataFrame, summary: pd.DataFrame) -> None:
    with st.expander("Inspect a reserve's underlying segments"):
        options = summary.sort_values("lift", ascending=False, na_position="last")["player"].tolist()
        if not options:
            st.info("No reserve segments are available in this selection.")
            return
        player = st.selectbox("Reserve to inspect", options, key="audit_player")
        rows = scored.loc[scored["player"].eq(player)].copy()
        st.caption("Source-row references connect these calculations to the supplied events. No outcome is assigned to a fabricated lineup.")
        if "action_count" in rows and rows["minutes"].sum() > 0:
            activity = rows["action_count"].sum() / rows["minutes"].sum()
            st.write(f"Observed activity: {activity:.2f} combined-team shots plus turnovers per minute. This is not a possession count.")
        columns = [
            "game_id", "date", "opponent", "period", "start_remaining_seconds", "minutes",
            "entry_margin", "net_points", "baseline_rate", "excess_points", "matched",
            "baseline_minutes", "baseline_games", "lineup", "opponent_lineup",
            "source_start_row", "source_end_row",
        ]
        st.dataframe(rows[[c for c in columns if c in rows]], hide_index=True, width="stretch")


def render() -> None:
    st.set_page_config(page_title="Sixth Man Advantage | USC", page_icon="🏀", layout="wide")
    _style()
    season = os.environ.get("USC_SEASON", "2025-2026")
    if not re.fullmatch(r"20\d{2}-20\d{2}", season):
        st.error("Invalid USC_SEASON. Use a supplied season identifier such as 2025-2026.")
        return
    root = Path(os.environ.get("USC_PROCESSED_ROOT", str(PROJECT_ROOT / "data" / "processed")))
    data_dir = root / season
    path = data_dir / "segments.csv"
    if "USC_PROCESSED_ROOT" not in os.environ and not path.exists():
        # Hosted app: no local pipeline output, so read the committed compact export.
        data_dir = PROJECT_ROOT / "deploy" / season
        path = data_dir / "segments.csv.gz"
    st.markdown(f'<div class="eyebrow">USC SPORTS DATA ANALYTICS · {season}</div>', unsafe_allow_html=True)
    st.title("The Sixth Man Advantage")
    st.markdown('<p class="decision-question">Which bench player fits this rotation situation?</p>', unsafe_allow_html=True)
    st.caption("One supplied season · observed rotation fit · supplied competition data only")

    if not path.exists():
        st.info("No processed competition data is available yet. Run the pipeline to build this season's dashboard.")
        st.code(f'.\\.venv\\Scripts\\python.exe -m src.pipeline --season {season}', language="powershell")
        st.caption("The dashboard never substitutes fabricated demo results for missing data.")
        return
    try:
        run = read_report(data_dir / "run.json")
        if run.get("outputs_complete") is not True or run.get("season") != season:
            raise ValueError("The selected season has no successfully completed pipeline run.")
        signature = (path.stat().st_mtime_ns, path.stat().st_size)
        segments = load_segments(str(path), signature)
        coverage = read_report(data_dir / "coverage.json")
        validation = read_report(data_dir / "validation.json")
    except (ValueError, OSError, pd.errors.ParserError) as exc:
        st.error(f"The processed data cannot be used: {exc}")
        st.info("Re-run the pipeline and resolve validation failures before using the dashboard.")
        return

    with st.sidebar:
        st.markdown("### Set the rotation situation")
        st.caption(f"Season {season}. Change the pipeline season to analyze another season.")
        teams = sorted(segments["team"].dropna().unique().tolist())
        if not teams:
            st.error("No team identifiers are available.")
            return
        team = st.selectbox("Team", teams, key="team")
    try:
        with st.spinner("Matching reserve segments to comparable team situations…"):
            scored = score_team(str(path), signature, team)
    except (ValueError, TypeError, KeyError) as exc:
        st.error(f"Metrics are unavailable for this data: {exc}")
        return
    if scored.empty:
        st.info("No positive-duration reserve segments are available for this team.")
        _quality(coverage, validation)
        return

    with st.sidebar:
        stages = sorted(scored["data_set"].dropna().unique().tolist())
        default_stage = next((i for i, value in enumerate(stages) if "Regular Season" in value), 0)
        stage = st.selectbox("Competition stage", stages, index=default_stage, key="stage")
        stage_rows = scored.loc[scored["data_set"].eq(stage)]
        phases = [value for value in ["Q1", "Q2", "Q3", "Q4 early", "Q4 late", "OT"] if value in set(stage_rows["phase"])]
        margins = [value for value in ["Trailing 16+", "Trailing 6–15", "Within 5", "Leading 6–15", "Leading 16+"] if value in set(stage_rows["margin_band"])]
        starter_loads = sorted(stage_rows["opponent_starter_band"].unique().tolist())
        chosen_phases = st.multiselect("Period / time band", phases, default=phases, key="phase")
        chosen_margins = st.multiselect("Entry score margin", margins, default=margins, key="margin")
        chosen_loads = st.multiselect("Opponent starters on court", starter_loads, default=starter_loads, key="starter_load")
        with st.expander("Narrow the exposure"):
            opponents = sorted(stage_rows["opponent"].dropna().unique().tolist())
            chosen_opponents = st.multiselect("Opponent teams (blank = all)", opponents, key="opponents")
            games = sorted(stage_rows["game_id"].astype(str).unique().tolist())
            chosen_games = st.multiselect("Games (blank = all)", games, key="games")
            chosen_players = st.multiselect("Reserves (blank = all)", sorted(stage_rows["player"].unique().tolist()), key="players")
        st.markdown("### Evidence threshold")
        min_minutes = st.number_input("Minimum matched minutes", min_value=1, max_value=1000, value=30, step=5, key="min_minutes")
        min_games = st.number_input("Minimum matched games", min_value=1, max_value=100, value=5, step=1, key="min_games")
        weighting = st.toggle("Weight by game stakes", value=True, key="stakes",
                              help="Counts each minute by how much one possession could swing win probability "
                                   "at that score and time (1 = typical moment), using a model trained on earlier "
                                   "supplied seasons. Same benchmark; only the weighting changes.")
        prior = st.selectbox("Neutral prior (minutes)", [0, 60, 120, 240, 480, 960], index=4, key="prior", help="More prior minutes pull low-exposure estimates closer to zero. 480 is the value that best predicted second-half-of-season lift from first-half data (see docs/validation.md); the others are sensitivity checks.")
        st.caption("Game starters are identified separately in every game. Only game-bench exposure enters the reserve comparison.")

    filtered = stage_rows.loc[
        stage_rows["phase"].isin(chosen_phases)
        & stage_rows["margin_band"].isin(chosen_margins)
        & stage_rows["opponent_starter_band"].isin(chosen_loads)
    ].copy()
    for column, values in [("opponent", chosen_opponents), ("game_id", chosen_games), ("player", chosen_players)]:
        if values:
            filtered = filtered.loc[filtered[column].astype(str).isin(values)]
    st.subheader(f"{team} · context-matched bench lift")
    st.write("A reserve's team scoring margin above or below comparable player-off-court rotations, expressed per 12 minutes and tempered for sample size.")
    if filtered.empty:
        st.info("No reserve segments match this selection. Add a time band, score margin, or opponent starter-load band, or clear optional filters.")
        _methodology(prior)
        _quality(coverage, validation)
        return

    from src.metrics import summarize

    summary = summarize(filtered, prior_minutes=prior, min_minutes=min_minutes, min_games=min_games)
    measure = "leverage_lift" if weighting and summary["leverage_lift"].notna().any() else "lift"
    eligible = summary.loc[summary["eligible"]].sort_values(measure, ascending=False)
    cards = st.columns(3)
    cards[0].metric("Reserves with enough evidence", len(eligible))
    cards[1].metric("Median exposure matched", f"{summary['coverage'].median():.0%}")
    cards[2].metric("Games in selected exposure", filtered["game_id"].nunique())
    if eligible.empty:
        st.warning("No reserve meets the evidence threshold in this situation. Broaden the selection or lower the displayed threshold; unmatched segments cannot support a lift estimate.")
    else:
        st.altair_chart(bench_comparison(summary, measure), width="stretch")
        st.caption("Dots: displayed lift. Lines: descriptive 90% game-bootstrap intervals. Zero: matched benchmark. Shared team outcomes and nonrandom rotations prevent a causal interpretation.")
        leader = eligible.iloc[0]
        st.markdown(
            f"**Observed:** {leader['player']} has the highest displayed lift in this selection "
            f"({leader[measure]:+.2f} points per 12 {'stakes-weighted ' if measure != 'lift' else ''}minutes; "
            f"typical stakes of his minutes {leader['avg_leverage']:.2f}), based on {leader['matched_minutes']:.1f} "
            f"matched minutes across {int(leader['games'])} games; {leader['coverage']:.0%} of selected exposure matched. "
            "**Inference:** this identifies a promising rotation context, with unresolved confounding. "
            "**Coaching action:** review those segments on film before testing a rotation change."
        )
    with st.expander("Compare samples and unmatched exposure"):
        table = summary[["player", "lift", "leverage_lift", "avg_leverage", "raw_lift", "matched_minutes", "total_minutes", "coverage", "games", "total_games", "eligible"]].sort_values(measure, ascending=False, na_position="last")
        st.dataframe(
            table,
            column_config={
                "player": "Reserve", "lift": st.column_config.NumberColumn("Lift / 12 min", format="%+.2f"),
                "leverage_lift": st.column_config.NumberColumn("Stakes-weighted lift", format="%+.2f"),
                "avg_leverage": st.column_config.NumberColumn("Stakes of his minutes (1 = typical)", format="%.2f"),
                "raw_lift": st.column_config.NumberColumn("Unshrunk lift", format="%+.2f"),
                "matched_minutes": st.column_config.NumberColumn("Matched minutes", format="%.1f"),
                "total_minutes": st.column_config.NumberColumn("Selected minutes", format="%.1f"),
                "coverage": st.column_config.NumberColumn("Matched share (0–1)", format="%.2f"),
                "games": "Matched games", "total_games": "Selected games", "eligible": "Meets threshold",
            },
            hide_index=True, width="stretch",
        )
    _audit(filtered, summary)
    _methodology(prior)
    _quality(coverage, validation)
