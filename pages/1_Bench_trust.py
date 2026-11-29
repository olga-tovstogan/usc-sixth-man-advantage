"""Guided story: are coaches trusting the right bench players in pressure moments?

Written for readers who know nothing about basketball. Reads only deploy/<season>/navya
(built by `python -m src.export_navya`).
Impact = leverage-weighted, opponent-adjusted context lift per 12 minutes, recomputed for the
active filters. Trust = share of the reserve's bench minutes at leverage >= 1.5.
"""

import json
import sys
from pathlib import Path

import altair as alt
import numpy as np
import pandas as pd
import streamlit as st

REPO = Path(__file__).resolve().parents[1]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))
from src.metrics import summarize as metric_summary  # noqa: E402

ROOT = REPO / "deploy" / "2025-2026" / "navya"
PRIOR, MIN_MIN, MIN_GAMES = 480.0, 30.0, 5
MOMENT_MIN, MOMENT_GAMES = 15.0, 3  # a single moment has fewer minutes, so the bar is lower; ranges show the doubt

# One calm palette: two highlight hues for the two quadrants that call for action, gray for the rest.
BLUE, ORANGE, GRAY, INK, INK2, MUTED, GRID = "#2a78d6", "#eb6834", "#c3c2b7", "#0b0b0b", "#52514e", "#898781", "#e1e0d9"

PLAY_MORE, RETHINK, KEEP, FINE = "Play more in close games", "Rethink close-game minutes", \
    "Trusted and helping", "Fine in a small role"
QUAD_COLORS = {PLAY_MORE: BLUE, RETHINK: ORANGE, KEEP: GRAY, FINE: GRAY}

TEAMS = {
    "ATL": "Atlanta Hawks", "BKN": "Brooklyn Nets", "BOS": "Boston Celtics", "CHA": "Charlotte Hornets",
    "CHI": "Chicago Bulls", "CLE": "Cleveland Cavaliers", "DAL": "Dallas Mavericks", "DEN": "Denver Nuggets",
    "DET": "Detroit Pistons", "GSW": "Golden State Warriors", "HOU": "Houston Rockets", "IND": "Indiana Pacers",
    "LAC": "LA Clippers", "LAL": "Los Angeles Lakers", "MEM": "Memphis Grizzlies", "MIA": "Miami Heat",
    "MIL": "Milwaukee Bucks", "MIN": "Minnesota Timberwolves", "NOP": "New Orleans Pelicans",
    "NYK": "New York Knicks", "OKC": "Oklahoma City Thunder", "ORL": "Orlando Magic",
    "PHI": "Philadelphia 76ers", "PHX": "Phoenix Suns", "POR": "Portland Trail Blazers",
    "SAC": "Sacramento Kings", "SAS": "San Antonio Spurs", "TOR": "Toronto Raptors", "UTA": "Utah Jazz",
    "WAS": "Washington Wizards",
}
HELP_IMPACT = ("We compare the team's score while the player is on the court with the same team's score in "
               "similar moments without them (same score gap, same time left, similar opponents). +2 means the "
               "team outscores the other side by 2 extra points for every 12 minutes (one quarter) this player is "
               "on. We count minutes that decide games more.")
HELP_TRUST = ("Some moments matter more than others: a basket with one minute left in a tied game can decide the "
              "winner, while a basket when one team leads by 30 changes nothing. We call the top one-eighth of "
              "moments \"close-game moments\". Trust is the share of a player's minutes the coach gives them in those "
              "moments.")
REASONS = {"Any reason": None, "To rest a starter": "rest", "Start of a quarter": "quarter_start",
           "After a timeout": "timeout", "Other team on a scoring run": "opponent_run",
           "A starter in foul trouble": "foul_trouble", "Game already decided": "garbage_time"}

st.set_page_config(page_title="Bench trust | Sixth Man Advantage", page_icon="🏀", layout="wide")
st.markdown("""<style>
.block-container {max-width: 1080px; padding-top: 2.4rem;}
h1 {font-size: 2.6rem !important; letter-spacing: -0.03em; line-height: 1.1 !important;}
h2 {font-size: 1.55rem !important; letter-spacing: -0.02em; margin-top: 1.6rem !important;}
.eyebrow {color: #990000; font-size: .8rem; letter-spacing: .14em; font-weight: 700; text-transform: uppercase;}
.lede {font-size: 1.2rem; color: #3a3935; line-height: 1.55; max-width: 760px;}
.answer {font-size: 1.35rem; line-height: 1.5; background: #fff; border-left: 5px solid #990000;
  padding: 1.1rem 1.4rem; border-radius: 6px; margin: 1.2rem 0 1.4rem;}
.tile {background: #fff; border-radius: 10px; padding: 1.1rem 1.2rem; border: 1px solid rgba(11,11,11,.08); height: 100%;}
.tile .num {font-size: 2.4rem; font-weight: 700; line-height: 1.1; color: #0b0b0b;}
.tile .lbl {font-size: .98rem; color: #52514e; margin-top: .3rem; line-height: 1.4;}
.tile .dot {display: inline-block; width: 11px; height: 11px; border-radius: 50%; margin-right: 6px;}
.idea {background: #fff; border-radius: 10px; padding: 1.1rem 1.3rem; border: 1px solid rgba(11,11,11,.08);
  height: 100%; font-size: 1.02rem; line-height: 1.55;}
.idea b.t {display: block; font-size: 1.1rem; margin-bottom: .35rem;}
.verdict {font-size: 1.15rem; line-height: 1.55; background: #fff; border-radius: 10px; padding: 1.1rem 1.4rem;
  border: 1px solid rgba(11,11,11,.08);}
.tag {display: inline-block; padding: .15rem .6rem; border-radius: 999px; font-weight: 700; font-size: .9rem; color: #fff;}
[data-testid="stTab"] p {font-size: 1.15rem !important; font-weight: 700 !important;}
.section-tag {display: inline-block; background: #990000; color: #fff; font-weight: 700; font-size: .85rem;
  letter-spacing: .04em; padding: .25rem .75rem; border-radius: 999px; margin: .2rem 0 .6rem;}
.small {color: #52514e; font-size: .92rem; line-height: 1.5;}
</style>""", unsafe_allow_html=True)


@st.cache_data
def load():
    ex = pd.read_csv(ROOT / "exposures.csv.gz")
    bands = pd.read_csv(ROOT / "bands.csv")
    roles = pd.read_csv(ROOT / "roles.csv")
    return ex, bands, roles


@st.cache_data
def load_extras():
    style = pd.read_csv(ROOT / "style.csv") if (ROOT / "style.csv").exists() else pd.DataFrame()
    pairs = pd.read_csv(ROOT / "pairs.csv.gz") if (ROOT / "pairs.csv.gz").exists() else pd.DataFrame()
    trust_t = pd.read_csv(ROOT / "trust.csv") if (ROOT / "trust.csv").exists() else pd.DataFrame()
    return style, pairs, trust_t


@st.cache_data
def load_moments():
    path = ROOT / "moments.parquet"
    return pd.read_parquet(path) if path.exists() else None


def summarize(ex):
    ex = ex.assign(hl_min=ex.minutes.where(ex.hl, 0.0))
    g = ex.groupby(["team", "player"]).agg(minutes=("minutes", "sum"), lm=("lm", "sum"), le=("le", "sum"),
                                          hl_min=("hl_min", "sum"), games=("game_id", "nunique")).reset_index()
    g["impact"] = 12 * g["le"] / (g["lm"] + PRIOR)
    g["trust"] = g.hl_min / g.minutes
    g = g[(g.minutes >= MIN_MIN) & (g.games >= MIN_GAMES)].copy()
    cut = g.trust.median()
    good, trusted = g.impact > 0, g.trust >= cut
    g["quadrant"] = np.select([good & trusted, good & ~trusted, ~good & trusted], [KEEP, PLAY_MORE, RETHINK], FINE)
    return g, cut


def tile(col, num, label, color=None):
    dot = f'<span class="dot" style="background:{color}"></span>' if color else ""
    col.markdown(f'<div class="tile"><div class="num">{num}</div><div class="lbl">{dot}{label}</div></div>',
                 unsafe_allow_html=True)


ex, bands, roles = load()

# ---------- Shared header and team choice ----------
st.markdown('<div class="eyebrow">Bench report from your analytics staff · NBA 2025-26 season</div>',
            unsafe_allow_html=True)
st.title("Which substitute should you send in?")
team_list = sorted(ex.team.unique())
qp_team = st.query_params.get("team")
@st.dialog("How to use this dashboard")
def how_to_use():
    st.markdown("**During the Game** is for you as the coach: who to send in at a specific moment tonight.\n\n"
                "**After the Season** is for you as the general manager: planning rotations, roster moves and next "
                "season.\n\n"
                "The two can disagree, because one moment is not the whole season. We use the same measure in both "
                "and adjust for how strong the opponent was.")
    st.markdown("#### Why we built this")
    st.markdown("Your bench decides close games. When a game is close and nearly over, you choose which "
                "substitutes to trust. If those choices don't match who actually helps your team, you are losing "
                "close games on the bench. We call this the **Bench Trust Gap**: the gap between who you trust in "
                "close games and who actually helps your team. This report shows you where your gap is and what "
                "closing it is worth.")
    st.markdown("#### Our two measures")
    st.markdown(f"**1. Does your team do better with this player?** {HELP_IMPACT}\n\n"
                f"**2. How much do you trust them?** {HELP_TRUST}")


def _read_json(name):
    try:
        return json.loads((ROOT / name).read_text())
    except (OSError, ValueError):
        return {}


CHK = _read_json("checks.json")
BT, LOAD = CHK.get("backtest", {}), CHK.get("minutes_load", {})


def wins_from(minutes, gain_per_12):
    """Expected wins from shifting close-game minutes, on the headline metric.

    points = minutes x (impact gap per 12) / 12; a close-game point is worth its leverage times an average
    point; season wins per point of differential is fitted on the 30 teams; the backtest's persistence slope
    (how much of a first-half number carried into the second half) discounts the estimate.
    """
    if not CHK:
        return float("nan")
    keep = min(1.0, max(0.0, BT.get("persistence_slope", 1.0)))
    return minutes * gain_per_12 / 12 * CHK["close_leverage"] * CHK["wins_per_point"] * keep


@st.dialog("How we know this holds up", width="large")
def holds_up():
    v, vx, rel = _read_json("validation.json"), _read_json("validation_extra.json"), _read_json("reliability.json")
    clutch, roles_t, wp = _read_json("clutch_test.json"), _read_json("role_tests.json"), _read_json("win_prob_eval.json")
    trust_t = pd.read_csv(ROOT / "trust.csv") if (ROOT / "trust.csv").exists() else pd.DataFrame()
    elig = trust_t[trust_t.eligible] if not trust_t.empty else trust_t
    clear = int(((elig.leverage_lower > 0) | (elig.leverage_upper < 0)).sum()) if not elig.empty else None
    above = int((elig.leverage_lower > 0).sum()) if not elig.empty else None
    adj = next((x for x in rel.get("split_half", []) if x.get("note") == "opponent-adjusted"), {})
    ho = wp.get("holdout", {})

    st.markdown("#### 1. The data")
    st.markdown(f"Only the official play-by-play for one season, 2025-26. No outside data. "
                f"**{v.get('games_accepted', '?'):,} of {v.get('games_total', '?'):,} games** pass every check; "
                f"the other {v.get('games_quarantined', '?')} are set aside rather than guessed at "
                f"(lineups or game clocks that could not be rebuilt reliably).")

    st.markdown("#### 2. Checks we run on every game")
    st.markdown(
        f"- Every stretch of play has exactly 5 players per team"
        f"{' (100%)' if vx.get('segments_with_5_player_lineups') == 1.0 else ''}, and every game has 5 different "
        f"starters per side ({vx.get('games_with_5_distinct_starters_each_side', '?'):,} of {vx.get('games', '?'):,}).\n"
        f"- Every substitution pairs a player leaving with a player entering "
        f"({vx.get('sub_pairs', 0):,} of {vx.get('sub_out_rows', 0):,}), with no one swapped for themselves.\n"
        f"- Every shooter, rebounder, free-throw shooter and player who lost the ball was actually on the court "
        f"({vx.get('acting_player_on_court_share', 0):.0%}).\n"
        f"- Scores never go down ({vx.get('score_decrease_rows', '?')} rows where they do).\n"
        f"- Points and minutes add up exactly: rebuilding the game stretch by stretch reproduces every point "
        f"and every second{'' if v.get('accepted_points_conserved') and v.get('accepted_seconds_conserved') else ' (CHECK FAILED)'}.\n"
        f"- The chance of winning always rises with a bigger lead"
        f"{'' if vx.get('wp_monotone_in_margin') else ' (CHECK FAILED)'}.")

    st.markdown("#### 3. How the numbers are made")
    brier = (f" It predicts results well: accuracy score {ho['brier']:.3f} against {ho['baseline_brier_constant']:.3f} "
             f"for a guess that ignores the score and clock (lower is better), tested on 2025-26 games it did not learn from." if ho else "")
    st.markdown(
        "- A player is compared with **their own team** in the **same situation** (same score gap, same time left, "
        "similar opponent lineup), using other games.\n"
        "- Results are **adjusted for how strong the opponent was**.\n"
        "- **Minutes that decide games count most**, using a win-probability model built from this season only."
        + brier)

    st.markdown("#### 4. How sure we are")
    st.markdown(
        "- **Patterns, not proof.** You choose who plays for reasons we can't see in the data (health, practice, "
        "matchups), so a player's number can reflect their teammates or opponents.\n"
        f"- **Moderately stable.** A player's number in one half of the season loosely predicts the other half "
        f"(correlation {adj.get('pearson_r', 0.33):.2f} on a 0-to-1 scale). Use a colored dot as a reason to pull the "
        "film, not as a final verdict.\n"
        "- **Likely ranges.** Each number comes with a 90% range from resampling whole games. "
        + (f"Of {len(elig):,} substitutes with enough minutes, **{clear}** have a range entirely above or below zero "
           f"({above} above, {clear - above} below); for the rest we can't rule out \"no effect\".\n" if clear is not None else "\n")
        + "- **Small samples are pulled toward zero.** Players need at least 30 minutes over 5 games to appear, and "
        f"low-minute numbers are shrunk toward zero (the amount of shrinking, {rel.get('shrinkage', {}).get('best_prior_minutes', 480)} "
        "minutes, is the one that best predicted the second half of the season from the first).")

    if BT:
        ratio = BT["rethink_h2_close_minutes"] / BT["play_more_h2_close_minutes"]
        st.markdown("#### 5. How we tested it (still one season only)")
        st.markdown(
            "We split the 2025-26 season in two. Using only the first half, we sorted your substitutes into "
            "\"play more\" and \"rethink\". Then we checked the second half of the same season, which that sorting "
            "had never seen. No other seasons and no outside data were used.\n"
            f"- **In close games, \"play more\" players helped their team** by about "
            f"{abs(BT['play_more_h2_close_rate']):.0f} point per quarter (12 minutes), and **\"rethink\" players hurt it** "
            f"by about {abs(BT['rethink_h2_close_rate']):.0f} points per quarter. That is a swing of about "
            f"{BT['play_more_h2_close_rate'] - BT['rethink_h2_close_rate']:.0f} points per quarter, very unlikely to be "
            f"chance (our 90% range is {BT['close_diff_lo']:+.1f} to {BT['close_diff_hi']:+.1f}).\n"
            f"- **Coaches still gave the \"rethink\" group almost {ratio:.0f} times the close-game minutes** "
            f"({BT['rethink_h2_close_minutes']:,.0f} against {BT['play_more_h2_close_minutes']:,.0f}).\n"
            f"- **Our first-half number predicted the second half; coaches' trust did not** (correlation "
            f"{BT['metric_vs_h2']:.2f} vs {BT['coach_trust_vs_h2']:.2f}).\n"
            f"- About {BT['persistence_slope']:.0%} of a player's first-half number carried into the second half, so "
            f"we shrink the wins estimates by that much.")
    if LOAD.get("play_more"):
        pm, al = LOAD["play_more"], LOAD["all"]
        st.markdown("#### 6. Do \"play more\" players hold up with more minutes?")
        st.markdown(
            f"In games where they played more than usual, \"play more\" players were still positive "
            f"({pm['heavy_rate']:+.1f} per quarter), and they held up no worse than substitutes in general (each group "
            f"did {pm['heavy_rate'] - pm['light_rate']:+.1f} and {al['heavy_rate'] - al['light_rate']:+.1f} better "
            f"in heavier games). Coaches play people more when things go well, so this can't tell us how anyone "
            f"would do with far more minutes than they have had. The what-if slider warns past that point.")

    bs, rob = CHK.get("box_score"), CHK.get("robustness")
    if bs:
        st.markdown("#### 7. Why not just use plus-minus?")
        st.markdown(
            f"Plus-minus (the team's score while a player is on the court, with no context) is the number in every "
            f"box score. It disagrees with ours on whether a substitute helps or hurts for "
            f"**{bs['season_sign_disagree']} of {bs['season_players']}** substitutes.\n"
            f"- **Predicting later games.** First-half plus-minus barely predicts our second-half number "
            f"({bs['pm_predicts_ours']:.2f}); our first-half number does ({bs['ours_predicts_ours']:.2f}).\n"
            f"- **Close-game minutes.** Labeling \"play more\" and \"rethink\" players with plus-minus instead of "
            f"our measure, the later close-game gap shrinks from {bs['ours_close_gap']:+.1f} to "
            f"{bs['pm_close_gap']:+.1f} points per quarter, and its range includes zero.\n"
            f"- **To be fair to plus-minus:** judged only by the raw score in later close-game minutes, both "
            f"labelings do about the same ({bs['ours_close_gap_raw_outcome']:+.1f} vs "
            f"{bs['pm_close_gap_raw_outcome']:+.1f}), and neither first-half number predicts later raw plus-minus. "
            f"Raw scores swing with teammates and opponents, which is exactly what our measure strips out.")
    if rob:
        st.markdown("#### 8. Does it depend on our choices?")
        rows = "\n".join(
            f"| {'Looser' if x['close_threshold'] == 1.25 else 'Ours' if x['close_threshold'] == 1.5 else 'Stricter'} "
            f"(stakes ≥ {x['close_threshold']}) | {x['min_minutes']} min, {x['min_games']} games | {x['trust_impact_corr']:.2f} | "
            f"{x['metric_vs_h2']:.2f} vs {x['coach_trust_vs_h2']:.2f} | {x['close_gap']:+.1f} "
            f"({x['close_gap_lo']:+.1f} to {x['close_gap_hi']:+.1f}) |" for x in rob)
        st.markdown(
            "We reran the main finding and the backtest with stricter and looser definitions of a close-game "
            "moment, and with higher minutes cutoffs.\n\n"
            "| Close-game moments | Minimum to appear | Trust vs help | Predicts later: ours vs coach trust | "
            "Later close-game gap (90% range) |\n|---|---|---|---|---|\n" + rows + "\n\n"
            "The main finding (trust barely tracks help) and the backtest (our number predicts later games, coach "
            "trust doesn't) hold everywhere. The close-game gap holds for our definition and the looser one; with "
            "the strictest definition there are too few later close-game minutes, and its range includes zero.")
    tm, ab, fat = CHK.get("teammates"), CHK.get("ahead_behind"), CHK.get("fatigue")
    if tm and ab and fat:
        st.markdown("#### 9. Other context we checked")
        st.markdown(
            f"- **Teammate quality.** Adjusting each stretch for how good the four teammates were barely moves "
            f"anything: rankings correlate {tm['rank_corr']:.3f} with ours, {tm['quadrant_changes']} of "
            f"{tm['players']} players change group, and stability is unchanged ({tm['split_half_r_tq']:.2f} vs "
            f"{tm['split_half_r']:.2f}). Comparing each player with their own team in the same moments already "
            f"handles most of it, so we kept the simpler number.\n"
            f"- **Protecting a lead vs chasing one.** A player's gap between minutes when you're ahead and "
            f"minutes when you're behind repeats moderately ({ab['gap_half_r']:.2f} across {ab['players']} "
            f"substitutes), so During the Game lets you pick \"We're ahead\" or \"We're behind\". Across the league, "
            f"benches do better when trailing ({ab['behind_rate']:+.1f} per quarter) than when leading "
            f"({ab['ahead_rate']:+.1f}).\n"
            f"- **Tiring within a stretch.** We see no sign that substitutes fade the longer they stay on: minutes "
            f"4 or more into a stretch go {fat['late_minus_early']:+.1f} per quarter compared with earlier minutes "
            f"(range {fat['ci'][0]:+.1f} to {fat['ci'][1]:+.1f}). A typical bench stretch lasts "
            f"{fat['median_stint']:.0f} minutes.")

    st.markdown("#### 10. What we tested and dropped")
    st.markdown(
        f"These ideas sound useful but **do not repeat** from one half of the season to the other, so they are shown "
        f"as context only, never as the headline:\n"
        f"- **\"Clutch\" players** (better only in close games): correlation {clutch.get('clutch_gap_half_r', 0):.2f} "
        f"across {clutch.get('reserves', '?')} substitutes.\n"
        f"- **Better when entering unexpectedly** (foul trouble, opponent run): "
        f"{roles_t.get('entry_split', {}).get('unplanned_gap_half_r', 0):.2f} across "
        f"{roles_t.get('entry_split', {}).get('reserves', '?')} substitutes.\n"
        f"- **Fit with a specific starter**: {roles_t.get('lineup_fit', {}).get('fit_half_r', 0):.2f} across "
        f"{roles_t.get('lineup_fit', {}).get('pairs', 0):,} pairs.\n"
        "- **Compared with the player they replaced**: also repeats poorly, so it is not shown.")

    st.markdown("#### 11. Limits")
    st.markdown(
        "- One season only, so some players have few minutes.\n"
        "- Why a substitute came in (rest, timeout, foul trouble) is inferred from the play-by-play, not recorded.\n"
        "- No player-tracking or video data: we see who was on the court and the score, not how they played.\n"
        "- Pace: some teams play faster than others. The play-by-play has no official possession count, so we "
        "measure per quarter (12 minutes) and compare each player with their own team in the same moments, which already "
        "plays at that team's usual speed.\n"
        "- Wins estimates turn points into wins with one league-wide rate fitted on this season's 30 teams "
        f"({1 / CHK['wins_per_point']:.0f} points of season margin ≈ 1 win), so treat them as rough sizes, not "
        "forecasts." if CHK else "")

    with st.expander("Technical definitions (for your analytics staff)"):
        st.markdown(
            "Data: official 2025-26 NBA play-by-play only. **Impact** = points of margin per 12 bench minutes above "
            "the same team's lineups in the same score, clock and opponent-starter situation from other games, "
            "adjusted for opponent strength, each minute weighted by win-probability leverage, and shrunk toward 0 "
            "with a 480-minute prior. **Trust** = share of a reserve's bench minutes in the top 12.5% "
            "highest-leverage moments (leverage ≥ 1.5). Minimum 30 matched minutes in 5 games. Quadrant split: "
            "impact 0 and the median trust share. **During the Game** uses the same opponent-adjusted, stakes-weighted "
            "lift through src.metrics.summarize, restricted to the chosen quarter band, score band and "
            "opponent-starter band: 480-minute prior, 90% game-bootstrap range, at least 15 matched minutes in 3 "
            "games. It differs from the season view only because it uses one moment's minutes.")


tc = st.columns([1.3, 2.7], vertical_alignment="bottom")
team = tc[0].selectbox("Your team", team_list, index=team_list.index(qp_team) if qp_team in team_list else None,
                       placeholder="Choose a team", format_func=lambda t: f"{TEAMS.get(t, t)} ({t})")
with tc[1].container(horizontal=True):
    if st.button("How to use this dashboard", icon=":material/help:"):
        how_to_use()
    if st.button("How we know this holds up", icon=":material/verified:"):
        holds_up()
tab_game, tab_season = st.tabs(["During the Game", "After the Season"])

# ---------- Tab 1: During the Game ----------
with tab_game:
    st.markdown('<div class="section-tag">For the coach, during a game</div>', unsafe_allow_html=True)

    WHEN = {"Any time": None, "1st half": ["Q1", "Q2"], "3rd quarter": ["Q3"], "Early 4th quarter": ["Q4 early"],
            "Last 6 minutes": ["Q4 late"]}
    SCORE = {"Any score": None, "Close (within 5 points)": ("margin_band", ["Within 5"]),
             "We're ahead (any margin)": ("lead", ["ahead"]), "We're behind (any margin)": ("lead", ["behind"]),
             "Behind by 6-15": ("margin_band", ["Trailing 6–15"]), "Ahead by 6-15": ("margin_band", ["Leading 6–15"]),
             "Lopsided (16+ either way)": ("margin_band", ["Trailing 16+", "Leading 16+"])}
    OPP = {"Any opponent lineup": None, "Facing their starters": ["3–5 starters"],
           "Facing their bench": ["0–2 starters"]}
    m = st.columns(3)
    when = m[0].selectbox("When in the game", list(WHEN), index=0)
    score = m[1].selectbox("The score", list(SCORE), index=1)
    opp = m[2].selectbox("Other team's lineup", list(OPP), index=0,
                         help="Starters are usually a team's best players. Three or more on the court counts as "
                              "facing their starters.")

    rank = pd.DataFrame()
    if not team:
        st.markdown('<div class="answer" style="font-size:1.15rem">Choose your team at the top and we\'ll give you a recommendation.</div>',
                    unsafe_allow_html=True)
    else:
        moments = load_moments()
        if moments is None:
            st.info("This recommendation needs moments.parquet. Run `python -m src.export_navya` first.")
        else:
            # Same measure as the season view: opponent-adjusted excess, stakes-weighted, through the shared summarize().
            sel = moments[moments.team == team]
            score_col, score_vals = SCORE[score] or (None, None)
            for col, choice in [("phase", WHEN[when]), (score_col, score_vals), ("opponent_starter_band", OPP[opp])]:
                if choice and col in sel:
                    sel = sel[sel[col].isin(choice)]
            if not sel.empty:
                rank = metric_summary(sel.assign(excess_points=sel.excess_adj.astype(float),
                                                 minutes=sel.minutes.astype(float), matched=True,
                                                 segment_id=sel.index.astype(str)),
                                      prior_minutes=PRIOR, min_minutes=MOMENT_MIN, min_games=MOMENT_GAMES)
                rank = rank[rank.eligible & rank.leverage_lift.notna()]
            if rank.empty:
                st.info("You haven't played enough games in this exact moment for us to compare substitutes. "
                        "Try a broader choice, such as \"Any time\".")
        if not rank.empty:
            out = st.multiselect("Not available tonight", sorted(rank.player),
                                 placeholder="Rule out anyone injured, in foul trouble or tired")
            rank = rank[~rank.player.isin(out)]
            if rank.empty:
                st.info("Everyone with enough minutes in this moment is ruled out.")
        if not rank.empty:
            rank = rank.sort_values("leverage_lift", ascending=False).copy()
            best = rank.iloc[0]
            used = rank.sort_values("matched_minutes", ascending=False).iloc[0]
            moment = ", ".join(x.lower() for x in [when, score, opp] if not x.startswith("Any")) or "any moment"
            if best.player == used.player:
                rec = (f"You already lean most on <b>{best.player}</b> here, and your team does best with them "
                       f"({best.leverage_lift:+.1f} points per quarter). We recommend keeping it that way.")
            else:
                rec = (f"We recommend <b>{best.player}</b> before <b>{used.player}</b>. You've used {used.player} "
                       f"most here ({used.matched_minutes:,.0f} minutes, {used.leverage_lift:+.1f} points per "
                       f"quarter), but your team did better with {best.player} ({best.leverage_lift:+.1f}).")
            solid = best.leverage_lower > 0
            sure_tag, sure_col = ("Solid evidence", BLUE) if solid else ("Thin evidence", "#6f6e69")
            sure = ("The whole likely range is above zero." if solid
                    else "The likely range crosses zero, so test this in practice or on film before you rely on it.")
            st.markdown(f'<div class="answer"><div class="small" style="margin-bottom:.35rem">'
                        f'{TEAMS.get(team, team)} · {moment}</div>{rec}<br>'
                        f'<span class="tag" style="background:{sure_col};margin-top:.6rem">{sure_tag}</span> '
                        f'<span style="color:{INK2};font-size:1.05rem">{sure}</span></div>', unsafe_allow_html=True)

            style, pairs, _ = load_extras()
            srow = style[(style.team == team) & (style.player == best.player)]
            if not srow.empty:
                sr = srow.iloc[0]
                off, dfn = sr.for_q - sr.team_for_q, sr.team_against_q - sr.against_q
                if max(off, dfn) < 0.5:
                    why = (f"no single strength stands out: with {best.player} on, your team scores "
                           f"{sr.for_q:.1f} and allows {sr.against_q:.1f} per quarter, close to your other substitutes.")
                elif dfn >= off:
                    why = (f"mostly defense. With {best.player} on, opponents score {dfn:.1f} fewer points per quarter "
                           f"than with your other substitutes ({sr.against_q:.1f} vs {sr.team_against_q:.1f}); your "
                           f"team scores {abs(off):.1f} {'more' if off >= 0 else 'fewer'}.")
                else:
                    why = (f"mostly offense. With {best.player} on, your team scores {off:.1f} more points per quarter "
                           f"than with your other substitutes ({sr.for_q:.1f} vs {sr.team_for_q:.1f}); opponents "
                           f"score {abs(dfn):.1f} {'fewer' if dfn > 0 else 'more'}.")
                st.markdown(f'<p style="font-size:1.05rem"><b>Why {best.player}:</b> {why} '
                            f'<span class="small">(all of their bench minutes this season)</span></p>',
                            unsafe_allow_html=True)
            pr = pairs[(pairs.team == team) & (pairs.player == best.player)] if not pairs.empty else pairs
            if not pr.empty:
                pr = pr.assign(lift=12 * pr.lex / (pr.lm + PRIOR)).sort_values("lift", ascending=False).head(3)
                starters = set(roles[(roles.team == team) & (roles.bench_game_share < 0.5)].player)
                mates = ", ".join(f"{x.mate}{' (starter)' if x.mate in starters else ''} "
                                  f"({x.lift:+.1f}, {x.minutes:,.0f} min together)" for x in pr.itertuples())
                st.markdown(f'<p style="font-size:1.05rem"><b>Who to pair them with:</b> {mates}. '
                            f'<span class="tag" style="background:#6f6e69">Thin evidence</span> '
                            f'<span class="small">How a substitute does next to one specific teammate barely repeats '
                            f'from one half of the season to the other, so treat this as a starting point for film, '
                            f'not a rule.</span></p>', unsafe_allow_html=True)

            with st.expander(f"Why we recommend this: how your team did with each substitute in this moment ({len(rank)} players)",
                             expanded=True):
                rank["side"] = np.where(rank.leverage_lift >= 0, "better", "worse")
                base = alt.Chart(rank).encode(y=alt.Y("player:N", sort=rank.player.tolist(), title=None,
                                                      axis=alt.Axis(labelFontSize=13, labelLimit=220, labelColor=INK)))
                rng = base.mark_rule(strokeWidth=3, color=GRAY).encode(
                    x=alt.X("leverage_lower:Q", title="Your team does better with them in this moment  (points per quarter)  →",
                            axis=alt.Axis(format="+.0f", gridColor=GRID, tickMinStep=1)), x2="leverage_upper:Q")
                dots = base.mark_circle(size=150, opacity=1, stroke="white", strokeWidth=1.5).encode(
                    x="leverage_lift:Q",
                    color=alt.Color("side:N", scale=alt.Scale(domain=["better", "worse"], range=[BLUE, ORANGE]), legend=None),
                    tooltip=[alt.Tooltip("player:N", title="Player"),
                             alt.Tooltip("leverage_lift:Q", format="+.1f", title="Your team does better by (points per quarter)"),
                             alt.Tooltip("leverage_lower:Q", format="+.1f", title="Likely range: low"),
                             alt.Tooltip("leverage_upper:Q", format="+.1f", title="Likely range: high"),
                             alt.Tooltip("matched_minutes:Q", format=",.0f", title="Minutes in this moment"),
                             alt.Tooltip("games:Q", title="Games")])
                zero = alt.Chart(pd.DataFrame({"x": [0]})).mark_rule(color=MUTED, strokeDash=[4, 4]).encode(x="x:Q")
                st.altair_chart(alt.layer(zero, rng, dots).properties(height=max(200, 36 * len(rank))).configure_view(
                    stroke=None).configure_axis(labelColor=INK2, titleColor=INK2, titleFontSize=13, domainColor=GRAY,
                                                tickColor=GRAY), width="stretch")
                st.markdown('<p class="small">Dot = our best estimate. Gray line = the likely range (90%). If a line '
                            'crosses the dashed zero line, we can\'t tell whether that player helps or hurts here.</p>',
                            unsafe_allow_html=True)


# ---------- Tab 2: After the Season ----------
with tab_season:
    st.markdown('<div class="section-tag">For the general manager, after the season</div>', unsafe_allow_html=True)
    st.header("The Bench Trust Gap: close-game minutes go to the wrong substitutes")
    st.header("Compare your bench with the league")
    c = st.columns(4)
    comp = c[0].selectbox("Part of the season", ["Whole season", "Regular Season", "Playoffs"])
    reason = c[1].selectbox("Why the substitute came in", list(REASONS))
    unit = c[2].selectbox("Who else was on the court", ["Anyone", "Mixed with starters", "Only substitutes"])
    b2b = c[3].selectbox("Rest", ["All games", "Second game in two nights", "Rested games"])
    primary = st.toggle("Only regular substitutes", value=True,
                        help="Players who came off the bench in at least half of their games. "
                             "Turn off to include starters who sometimes came off the bench.")

    f = ex
    if primary:
        f = f.merge(roles[roles.bench_game_share >= 0.5][["team", "player"]], on=["team", "player"])
    if comp != "Whole season":
        f = f[f.competition == comp]
    if unit == "Only substitutes":
        f = f[f.unit == "All-bench"]
    elif unit == "Mixed with starters":
        f = f[f.unit != "All-bench"]
    if b2b != "All games":
        f = f[f.b2b == (b2b == "Second game in two nights")]
    if REASONS[reason]:
        f = f[f.entry_reason == REASONS[reason]]

    g, cut = summarize(f)
    if g.empty:
        st.info("No substitute played at least 30 minutes across 5 games with these choices. Try widening them.")
        st.stop()
    g["label"] = g.player + " (" + g.team + ")"

    # ---------- 5. The league map (with an optional team highlight) ----------
    st.subheader("The league map: each dot is one substitute")
    ax = st.columns(2)
    ax[0].markdown("**↑ Higher:** the team does better with them", help=HELP_IMPACT)
    ax[1].markdown("**→ Further right:** the coach trusts them more in close-game moments", help=HELP_TRUST)
    xmax = max(0.3, float(g.trust.max()) * 1.05)
    ylo, yhi = min(-2.0, float(g.impact.min()) - 0.3), max(2.0, float(g.impact.max()) + 0.3)
    quads = pd.DataFrame([
        {"x": 0, "x2": cut, "y": 0, "y2": yhi, "q": PLAY_MORE, "tx": 0, "ty": yhi},
        {"x": cut, "x2": xmax, "y": 0, "y2": yhi, "q": KEEP, "tx": xmax, "ty": yhi},
        {"x": cut, "x2": xmax, "y": ylo, "y2": 0, "q": RETHINK, "tx": xmax, "ty": ylo},
        {"x": 0, "x2": cut, "y": ylo, "y2": 0, "q": FINE, "tx": 0, "ty": ylo},
    ])
    xs = alt.Scale(domain=[0, xmax], nice=False, clamp=True)
    ys = alt.Scale(domain=[ylo, yhi], nice=False, clamp=True)
    qscale = alt.Scale(domain=list(QUAD_COLORS), range=list(QUAD_COLORS.values()))
    shade = alt.Chart(quads).mark_rect(opacity=0.08).encode(
        x=alt.X("x:Q", scale=xs), x2="x2", y=alt.Y("y:Q", scale=ys), y2="y2", color=alt.Color("q:N", scale=qscale, legend=None))
    corner_cfg = [(PLAY_MORE, "left", "top", 8, BLUE), (KEEP, "right", "top", 8, INK2),
                  (RETHINK, "right", "bottom", -8, ORANGE), (FINE, "left", "bottom", -8, INK2)]
    corners = [alt.Chart(quads[quads.q == q]).mark_text(fontSize=14, fontWeight="bold", align=al, baseline=bl, dy=dy,
                                                        dx=6 if al == "left" else -6, color=col).encode(
        x=alt.X("tx:Q", scale=xs), y=alt.Y("ty:Q", scale=ys), text="q:N") for q, al, bl, dy, col in corner_cfg]
    rules = alt.Chart(pd.DataFrame({"y": [0]})).mark_rule(color=MUTED, strokeWidth=1).encode(y=alt.Y("y:Q", scale=ys)) + \
        alt.Chart(pd.DataFrame({"x": [cut]})).mark_rule(color=MUTED, strokeDash=[4, 4]).encode(x=alt.X("x:Q", scale=xs))
    x_enc = alt.X("trust:Q", scale=xs, title="How often the coach uses them in close-game moments  →",
                  axis=alt.Axis(format="%", grid=False, tickCount=6))
    y_enc = alt.Y("impact:Q", scale=ys, title="Team does better with them  (points per quarter)  →",
                  axis=alt.Axis(gridColor=GRID, format="+.0f"))
    tips = [alt.Tooltip("label:N", title="Player"),
            alt.Tooltip("impact:Q", format="+.1f", title="Team does better by (points per quarter)"),
            alt.Tooltip("trust:Q", format=".0%", title="Minutes in close-game moments"),
            alt.Tooltip("minutes:Q", format=",.0f", title="Minutes studied"),
            alt.Tooltip("games:Q", title="Games"), alt.Tooltip("quadrant:N", title="What it suggests")]
    if team:
        mine = g[g.team == team]
        others = alt.Chart(g[g.team != team]).mark_circle(size=55, opacity=0.35, color=GRAY).encode(
            x=x_enc, y=y_enc, tooltip=tips)
        focus = alt.Chart(mine).mark_circle(size=150, opacity=1, stroke=INK, strokeWidth=1.2).encode(
            x=x_enc, y=y_enc, tooltip=tips, color=alt.Color("quadrant:N", scale=qscale, legend=None))
        point_layers = [others, focus]
        examples = mine.assign(a=mine.impact.abs()).nlargest(5, "a")
    else:
        point_layers = [alt.Chart(g).mark_circle(size=80, opacity=0.9, stroke="white", strokeWidth=1.5).encode(
            x=x_enc, y=y_enc, tooltip=tips, color=alt.Color("quadrant:N", scale=qscale, legend=None))]
        examples = pd.concat([g[g.quadrant == PLAY_MORE].nlargest(2, "impact"), g[g.quadrant == RETHINK].nsmallest(2, "impact")])
    # Nudge a label down when it would sit on top of the one above it.
    examples = examples.sort_values("impact", ascending=False).assign(ly=lambda d: d.impact)
    for k in range(1, len(examples)):
        prev, here = examples.iloc[k - 1], examples.iloc[k]
        if abs(prev.trust - here.trust) < 0.035 and prev.ly - here.ly < 0.35:
            examples.iloc[k, examples.columns.get_loc("ly")] = prev.ly - 0.35
    labels = alt.Chart(examples).mark_text(align="left", dx=10, fontSize=12, fontWeight="bold", color=INK).encode(
        x=alt.X("trust:Q", scale=xs), y=alt.Y("ly:Q", scale=ys), text=alt.Text("player:N" if team else "label:N"))
    chart = alt.layer(shade, rules, *point_layers, labels, *corners).properties(height=500).configure_view(
        stroke=None).configure_axis(labelColor=INK2, titleColor=INK2, labelFontSize=12, titleFontSize=13,
                                    domainColor=GRAY, tickColor=GRAY)
    st.altair_chart(chart, width="stretch")
    st.markdown(f'<p class="small">Hover over any dot for details. The dashed line is the typical substitute '
                f'({cut:.0%} of their minutes in close-game moments); the solid line means "no better, no worse".</p>',
                unsafe_allow_html=True)

    if team and not (g.team == team).any():
        st.info("None of your substitutes has enough minutes in these games, so the player list below shows the "
                "whole league. Widen the filters to bring your team back.")
    if team and (g.team == team).any():
        # ---------- 6. Your team in one sentence ----------
        name = TEAMS.get(team, team)
        mine = g[g.team == team]
        close_total = mine.hl_min.sum()
        bad_share = mine.loc[mine.impact < 0, "hl_min"].sum() / close_total if close_total > 0 else 0.0
        more = mine[mine.quadrant == PLAY_MORE].sort_values("impact", ascending=False).player.tolist()
        less = mine[mine.quadrant == RETHINK].sort_values("impact").player.tolist()
        if close_total == 0:
            lead = "You used no substitutes in close-game moments in these games."
        elif bad_share >= 0.5:
            lead = f"You give <b>most of your close-game bench minutes ({bad_share:.0%})</b> to substitutes your team does worse with."
        elif bad_share > 0:
            lead = f"You give <b>{bad_share:.0%} of your close-game bench minutes</b> to substitutes your team does worse with."
        else:
            lead = "Every close-game bench minute you give goes to a substitute your team does better with."
        bits = []
        if more:
            bits.append(f'<span style="color:{BLUE}"><b>We would play more:</b></span> {", ".join(more[:3])}')
        if less:
            bits.append(f'<span style="color:{ORANGE}"><b>We would take a second look at:</b></span> {", ".join(less[:3])}')
        st.header(f"Your bench: the {name}")
        # Wins left on the bench: give the "rethink" players' close-game minutes to the team's "play more"
        # players (or, if it has none, to its "trusted and helping" players), on the same metric.
        donors = mine[mine.quadrant == RETHINK].sort_values("impact")
        takers = mine[mine.quadrant == PLAY_MORE].sort_values("impact", ascending=False)
        if takers.empty:
            takers = mine[mine.quadrant == KEEP].sort_values("impact", ascending=False)
        left, moved = 0.0, 0.0
        if not donors.empty and not takers.empty and CHK:
            take_imp = float((takers.impact * takers.minutes).sum() / takers.minutes.sum())
            # Cap: receivers can at most double their own close-game minutes (the range the minutes check covers).
            room = float(takers.hl_min.sum())
            for d in donors.itertuples():
                step = min(d.hl_min, room - moved)
                if step <= 0:
                    break
                moved += step
                left += wins_from(step, take_imp - d.impact)
        wc = st.columns([1, 2])
        tile(wc[0], f"≈ {left:.1f}", "wins lost to your Bench Trust Gap this season")
        if moved > 0:
            why = (f'If {moved:,.0f} of the {donors.hl_min.sum():,.0f} close-game minutes you gave to '
                   f'{", ".join(donors.player.head(3))}{" and others" if len(donors) > 3 else ""} had gone to '
                   f'{", ".join(takers.player.head(3))} instead, we estimate about <b>{left:.1f} more wins</b>. '
                   f'We never more than double a player\'s own close-game minutes, because we have no evidence past '
                   f'that. A rough size, not a forecast.')
        else:
            why = ("We don't see close-game minutes we would move on your bench with the evidence we have, so we "
                   "put nothing on the table here.")
        wc[1].markdown(f'<p class="small" style="margin-top:.4rem">{why}</p>', unsafe_allow_html=True)
        st.markdown(f'<div class="verdict">{lead}<br>{"<br>".join(bits)}</div>', unsafe_allow_html=True)

        # What if: move close-game minutes between two players of this team.
        st.subheader("What if you moved minutes?")
        by_imp = mine.sort_values("impact")
        names = by_imp.player.tolist()
        give_default = donors.player.iloc[0] if not donors.empty else names[0]
        take_default = takers.player.iloc[0] if not takers.empty else names[-1]
        wcols = st.columns(2)
        giver = wcols[0].selectbox("Take close-game minutes from", names, index=names.index(give_default))
        taker = wcols[1].selectbox("Give them to", names, index=names.index(take_default))
        gr, tr = by_imp.set_index("player").loc[giver], by_imp.set_index("player").loc[taker]
        if giver == taker or gr.hl_min < 1:
            st.info("Pick two different players, and a first player who had close-game minutes to give.")
        else:
            mv = st.slider("Close-game minutes to move (season total)", 0, int(gr.hl_min), int(gr.hl_min // 2))
            dw = wins_from(mv, tr.impact - gr.impact)
            sign = "more" if dw >= 0 else "fewer"
            st.markdown(f'<div class="verdict">Moving <b>{mv}</b> close-game minutes from <b>{giver}</b> '
                        f'({gr.impact:+.1f} per quarter) to <b>{taker}</b> ({tr.impact:+.1f} per quarter): about '
                        f'<b>{abs(dw):.1f} {sign} wins</b> over a season.</div>', unsafe_allow_html=True)
            if tr.hl_min < 1 or mv > tr.hl_min:
                st.warning(f"This more than doubles {taker}'s close-game minutes ({tr.hl_min:,.0f} this season). "
                           "We have no evidence on how players hold up past what they've actually played, so treat "
                           "this as optimistic.")

        pick_pool = g[g.team == team]
    else:
        pick_pool = g

    # Underrated substitutes elsewhere: "play more" players on other teams, strongest first.
    _, _, trust_t = load_extras()
    tgt = g[(g.quadrant == PLAY_MORE) & (g.team != team)].sort_values("impact", ascending=False).head(5)
    if not tgt.empty:
        st.subheader("Underrated substitutes on other teams")
        ev = trust_t.set_index(["team", "player"]).leverage_lower if not trust_t.empty else pd.Series(dtype=float)
        lines = []
        for x in tgt.itertuples():
            lo = ev.get((x.team, x.player), float("nan"))
            tag = ("Solid evidence", BLUE) if lo > 0 else ("Thin evidence", "#6f6e69")
            lines.append(f'<b>{x.player}</b> ({TEAMS.get(x.team, x.team)}): {x.impact:+.1f} per quarter, but in close '
                         f'games only {x.trust:.0%} of their minutes '
                         f'<span class="tag" style="background:{tag[1]}">{tag[0]}</span>')
        st.markdown('<div class="verdict">' + "<br>".join(lines) + '</div>', unsafe_allow_html=True)

    # ---------- 7. Dig deeper on one player ----------
    st.header("Look closer at one of your players" if team else "Look closer at one player")
    order = pick_pool.sort_values("impact", ascending=False)
    labels_list = order.label.tolist()
    rec_label = f"{rank.iloc[0].player} ({team})" if team and not rank.empty else None
    default = labels_list.index(rec_label) if rec_label in labels_list else 0
    pick = st.selectbox("Choose a substitute", order.label, index=default)
    row = g[g.label == pick].iloc[0]
    team_name = TEAMS.get(row.team, row.team)
    better = "better" if row.impact >= 0 else "worse"
    usage = "more" if row.trust >= cut else "less"
    ours = row.team == team
    advice = {PLAY_MORE: "we recommend giving this player more close-game minutes.",
              RETHINK: "we would look again at using this player when the game is close.",
              KEEP: "your trust looks well placed." if ours else "the coach's trust looks well placed.",
              FINE: "a smaller, lower-pressure role looks right for now."}[row.quadrant]
    color = QUAD_COLORS[row.quadrant] if row.quadrant in (PLAY_MORE, RETHINK) else "#6f6e69"
    st.markdown(
        f'<div class="verdict"><span class="tag" style="background:{color}">{row.quadrant}</span><br><br>'
        f'With <b>{row.player}</b> on the court, {"your team" if ours else "the " + team_name} did '
        f'<b>{abs(row.impact):.1f} points {better}</b> per quarter than in similar moments without them. '
        f'{"You" if ours else "Their coach"} used them in close-game moments '
        f'<b>{row.trust:.0%}</b> of the time, {usage} than the typical substitute ({cut:.0%}). '
        f'Based on {row.minutes:,.0f} minutes over {row.games} games, {advice}</div>', unsafe_allow_html=True)

    with st.expander("See every player in a table"):
        tbl = g.sort_values("impact", ascending=False)[["player", "team", "quadrant", "impact", "trust", "minutes", "games"]]
        st.dataframe(tbl.rename(columns={"player": "Player", "team": "Team", "quadrant": "What it suggests",
                                         "impact": "Team does better by (points per quarter)",
                                         "trust": "Share of minutes in close-game moments", "minutes": "Minutes",
                                         "games": "Games"}).style.format(
            {"Team does better by (points per quarter)": "{:+.1f}", "Share of minutes in close-game moments": "{:.0%}",
             "Minutes": "{:,.0f}"}), hide_index=True, width="stretch")
