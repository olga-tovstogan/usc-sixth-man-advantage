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
HELP_IMPACT = ("We compare the score while the player is on the court with the same team's score in similar "
               "moments without them (same score gap, same time left, similar opponents). +2 means the team "
               "outscores the other side by 2 extra points for every 12 minutes (one quarter) this player is on. "
               "Minutes that decide games count more.")
HELP_TRUST = ("Some moments matter more than others: a basket with one minute left in a tied game can decide the "
              "winner, while a basket when one team leads by 30 changes nothing. We call the top one-eighth of "
              "moments \"close-game moments\". Trust is the share of a player's minutes that happen in them.")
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
    shots = pd.read_parquet(ROOT / "shots.parquet")
    bands = pd.read_csv(ROOT / "bands.csv")
    roles = pd.read_csv(ROOT / "roles.csv")
    return ex, shots, bands, roles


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


def correlation_words(r):
    a = abs(r)
    if a < 0.15:
        return "almost nothing"
    if a < 0.35:
        return "only a little"
    return "a fair amount"


ex, shots, bands, roles = load()

# ---------- Shared header and team choice ----------
st.markdown('<div class="eyebrow">USC Sports Analytics · NBA 2025-26 season</div>', unsafe_allow_html=True)
st.title("Which substitute should the coach send in?")
team_list = sorted(ex.team.unique())
qp_team = st.query_params.get("team")
@st.dialog("How to use this dashboard")
def how_to_use():
    st.markdown("**During the Game** is for one decision in one game: who to send in at a specific moment.\n\n"
                "**After the Season** is for planning rotations, roster moves and next season.\n\n"
                "The two can disagree, because one moment is not the whole season. Both use the same measure and "
                "adjust for how strong the opponent was.")
    st.markdown("#### The problem")
    st.markdown("Every team has five players on the court and a bench of substitutes. When a game is close and "
                "nearly over, the coach picks which substitutes to trust. If those picks don't match who actually "
                "helps the team, close games are being lost on the bench.")
    st.markdown("#### Two ideas you need")
    st.markdown(f"**1. Does the team do better with this player?** {HELP_IMPACT}\n\n"
                f"**2. How much does the coach trust them?** {HELP_TRUST}")


def _read_json(name):
    try:
        return json.loads((ROOT / name).read_text())
    except (OSError, ValueError):
        return {}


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
             f"for a guess that ignores the score and clock (lower is better), tested on games it did not learn from." if ho else "")
    st.markdown(
        "- A player is compared with **their own team** in the **same situation** (same score gap, same time left, "
        "similar opponent lineup), using other games.\n"
        "- Results are **adjusted for how strong the opponent was**.\n"
        "- **Minutes that decide games count most**, using a win-probability model built from this season only."
        + brier)

    st.markdown("#### 4. How sure we are")
    st.markdown(
        "- **Patterns, not proof.** Coaches choose who plays for reasons we can't see, so a player's number can "
        "reflect their teammates or matchups.\n"
        f"- **Moderately stable.** A player's number in one half of the season loosely predicts the other half "
        f"(correlation {adj.get('pearson_r', 0.33):.2f} on a 0-to-1 scale). Treat a colored dot as a reason to watch "
        "the film, not a final verdict.\n"
        "- **Likely ranges.** Each number comes with a 90% range from resampling whole games. "
        + (f"Of {len(elig):,} substitutes with enough minutes, **{clear}** have a range entirely above or below zero "
           f"({above} above, {clear - above} below); for the rest we can't rule out \"no effect\".\n" if clear is not None else "\n")
        + "- **Small samples are pulled toward zero.** Players need at least 30 minutes over 5 games to appear, and "
        f"low-minute numbers are shrunk toward zero (the amount of shrinking, {rel.get('shrinkage', {}).get('best_prior_minutes', 480)} "
        "minutes, is the one that best predicted the second half of the season from the first).")

    st.markdown("#### 5. What we tested and dropped")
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
        "- **Compared with the player they replaced**: also repeats poorly, so it sits in \"More detail\" only.")

    st.markdown("#### 6. Limits")
    st.markdown(
        "- One season only, so some players have few minutes.\n"
        "- Why a substitute came in (rest, timeout, foul trouble) is inferred from the play-by-play, not recorded.\n"
        "- No player-tracking or video data: we see who was on the court and the score, not how they played.")

    with st.expander("Technical definitions (for analysts)"):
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
    st.markdown('<p class="lede">Pick a moment in the game. We look at every game your team played this season '
                'and tell you which bench player the team did best with in that kind of moment.</p>',
                unsafe_allow_html=True)

    WHEN = {"Any time": None, "1st half": ["Q1", "Q2"], "3rd quarter": ["Q3"], "Early 4th quarter": ["Q4 early"],
            "Last 6 minutes": ["Q4 late"]}
    SCORE = {"Any score": None, "Close (within 5 points)": ["Within 5"], "Behind by 6-15": ["Trailing 6–15"],
             "Ahead by 6-15": ["Leading 6–15"], "Lopsided (16+ either way)": ["Trailing 16+", "Leading 16+"]}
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
        st.markdown('<div class="answer" style="font-size:1.15rem">Choose a team at the top to get a recommendation.</div>',
                    unsafe_allow_html=True)
    else:
        moments = load_moments()
        if moments is None:
            st.info("This step needs moments.parquet. Run `python -m src.export_navya` first.")
        else:
            # Same measure as the season view: opponent-adjusted excess, stakes-weighted, through the shared summarize().
            sel = moments[moments.team == team]
            for col, choice in [("phase", WHEN[when]), ("margin_band", SCORE[score]), ("opponent_starter_band", OPP[opp])]:
                if choice:
                    sel = sel[sel[col].isin(choice)]
            if not sel.empty:
                rank = metric_summary(sel.assign(excess_points=sel.excess_adj.astype(float),
                                                 minutes=sel.minutes.astype(float), matched=True,
                                                 segment_id=sel.index.astype(str)),
                                      prior_minutes=PRIOR, min_minutes=MOMENT_MIN, min_games=MOMENT_GAMES)
                rank = rank[rank.eligible & rank.leverage_lift.notna()]
            if rank.empty:
                st.info("Not enough games in this exact moment to compare substitutes. Try a broader choice, such as "
                        "\"Any time\".")
        if not rank.empty:
            rank = rank.sort_values("leverage_lift", ascending=False).copy()
            best = rank.iloc[0]
            used = rank.sort_values("matched_minutes", ascending=False).iloc[0]
            moment = ", ".join(x.lower() for x in [when, score, opp] if not x.startswith("Any")) or "any moment"
            if best.player == used.player:
                rec = (f"The coach already leans most on <b>{best.player}</b> here, and the team does best with them "
                       f"({best.leverage_lift:+.1f} points per 12 minutes). Keep it that way.")
            else:
                rec = (f"Try <b>{best.player}</b> before <b>{used.player}</b>. The coach used {used.player} most here "
                       f"({used.matched_minutes:,.0f} minutes, {used.leverage_lift:+.1f} points per 12 minutes), but the "
                       f"team did better with {best.player} ({best.leverage_lift:+.1f}).")
            solid = best.leverage_lower > 0
            sure_tag, sure_col = ("Solid evidence", BLUE) if solid else ("Thin evidence", "#6f6e69")
            sure = ("The whole likely range is above zero." if solid
                    else "The likely range crosses zero, so treat this as something to test in practice or on film, "
                         "not a sure thing.")
            st.markdown(f'<div class="answer"><div class="small" style="margin-bottom:.35rem">'
                        f'{TEAMS.get(team, team)} · {moment}</div>{rec}<br>'
                        f'<span class="tag" style="background:{sure_col};margin-top:.6rem">{sure_tag}</span> '
                        f'<span style="color:{INK2};font-size:1.05rem">{sure}</span></div>', unsafe_allow_html=True)

            with st.expander(f"Why: how the team did with each substitute in this moment ({len(rank)} players)",
                             expanded=True):
                rank["side"] = np.where(rank.leverage_lift >= 0, "better", "worse")
                base = alt.Chart(rank).encode(y=alt.Y("player:N", sort=rank.player.tolist(), title=None,
                                                      axis=alt.Axis(labelFontSize=13, labelLimit=220, labelColor=INK)))
                rng = base.mark_rule(strokeWidth=3, color=GRAY).encode(
                    x=alt.X("leverage_lower:Q", title="Team does better with them in this moment  (points per 12 minutes)  →",
                            axis=alt.Axis(format="+.0f", gridColor=GRID, tickMinStep=1)), x2="leverage_upper:Q")
                dots = base.mark_circle(size=150, opacity=1, stroke="white", strokeWidth=1.5).encode(
                    x="leverage_lift:Q",
                    color=alt.Color("side:N", scale=alt.Scale(domain=["better", "worse"], range=[BLUE, ORANGE]), legend=None),
                    tooltip=[alt.Tooltip("player:N", title="Player"),
                             alt.Tooltip("leverage_lift:Q", format="+.1f", title="Team does better by (pts / 12 min)"),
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
    st.header("The problem: coaches may be trusting the wrong substitutes when games are on the line")
    st.header("Explore the league")
    st.markdown('<p class="small">Narrow the games to see whether the pattern holds.</p>', unsafe_allow_html=True)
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
    r = g.impact.corr(g.trust) if len(g) > 2 else 0.0
    n_more, n_rethink = int((g.quadrant == PLAY_MORE).sum()), int((g.quadrant == RETHINK).sum())

    # ---------- 5. The league map (with an optional team highlight) ----------
    st.subheader("The league map: each dot is one substitute")
    ax = st.columns(2)
    ax[0].markdown("**↑ Higher:** the team does better with them", help=HELP_IMPACT)
    ax[1].markdown("**→ Further right:** the coach trusts them more in close-game moments", help=HELP_TRUST)
    st.markdown('<p class="small">The two colored corners are where a coach could act. Your chosen team is '
                'highlighted.</p>', unsafe_allow_html=True)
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
    y_enc = alt.Y("impact:Q", scale=ys, title="Team does better with them  (points per 12 minutes)  →",
                  axis=alt.Axis(gridColor=GRID, format="+.0f"))
    tips = [alt.Tooltip("label:N", title="Player"),
            alt.Tooltip("impact:Q", format="+.1f", title="Team does better by (pts / 12 min)"),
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

    # ---------- What the exploration shows ----------
    st.header("What the map shows")
    st.markdown(f'<div class="answer"><b>{'The problem is real.' if abs(r) < 0.35 else 'The problem is smaller in these games.'}</b> How much a coach trusts a substitute in '
                f'tense moments has <b>{correlation_words(r)}</b> to do with whether that player helps the team '
                f'outscore the opponent. Some helpful players sit when it matters, and some trusted players hurt.</div>',
                unsafe_allow_html=True)
    t = st.columns(3)
    tile(t[0], f"{len(g):,}", "substitutes studied across all 30 teams")
    tile(t[1], f"{n_more}", "help the team but rarely get the call in close games", BLUE)
    tile(t[2], f"{n_rethink}", "get the call in close games but the team does worse with them", ORANGE)


    if team and not (g.team == team).any():
        st.info(f"No {TEAMS.get(team, team)} substitute has enough minutes in these games, so the player list "
                "below shows the whole league. Widen the filters to bring the team back.")
    if team and (g.team == team).any():
        # ---------- 6. Your team in one sentence ----------
        name = TEAMS.get(team, team)
        mine = g[g.team == team]
        close_total = mine.hl_min.sum()
        bad_share = mine.loc[mine.impact < 0, "hl_min"].sum() / close_total if close_total > 0 else 0.0
        more = mine[mine.quadrant == PLAY_MORE].sort_values("impact", ascending=False).player.tolist()
        less = mine[mine.quadrant == RETHINK].sort_values("impact").player.tolist()
        if close_total == 0:
            lead = f"The {name} used no substitutes in close-game moments in these games."
        elif bad_share >= 0.5:
            lead = f"The {name} give <b>most of their close-game bench minutes ({bad_share:.0%})</b> to substitutes the team does worse with."
        elif bad_share > 0:
            lead = f"The {name} give <b>{bad_share:.0%} of their close-game bench minutes</b> to substitutes the team does worse with."
        else:
            lead = f"Every close-game bench minute for the {name} goes to a substitute the team does better with."
        bits = []
        if more:
            bits.append(f'<span style="color:{BLUE}"><b>Could play more:</b></span> {", ".join(more[:3])}')
        if less:
            bits.append(f'<span style="color:{ORANGE}"><b>Worth a second look:</b></span> {", ".join(less[:3])}')
        st.header(f"Your team: the {name}")
        st.markdown(f'<div class="verdict">{lead}<br>{"<br>".join(bits)}</div>', unsafe_allow_html=True)

        pick_pool = g[g.team == team]
    else:
        pick_pool = g

    # ---------- 7. Dig deeper on one player ----------
    st.header("Dig deeper on one player")
    order = pick_pool.sort_values("impact", ascending=False)
    labels_list = order.label.tolist()
    rec_label = f"{rank.iloc[0].player} ({team})" if team and not rank.empty else None
    default = labels_list.index(rec_label) if rec_label in labels_list else 0
    pick = st.selectbox("Choose a substitute", order.label, index=default)
    row = g[g.label == pick].iloc[0]
    team_name = TEAMS.get(row.team, row.team)
    better = "better" if row.impact >= 0 else "worse"
    usage = "more" if row.trust >= cut else "less"
    advice = {PLAY_MORE: "a coach could try giving this player more close-game minutes.",
              RETHINK: "a coach could look again at using this player when the game is close.",
              KEEP: "the coach's trust looks well placed.",
              FINE: "a smaller, lower-pressure role looks right for now."}[row.quadrant]
    color = QUAD_COLORS[row.quadrant] if row.quadrant in (PLAY_MORE, RETHINK) else "#6f6e69"
    st.markdown(
        f'<div class="verdict"><span class="tag" style="background:{color}">{row.quadrant}</span><br><br>'
        f'With <b>{row.player}</b> on the court, the {team_name} did <b>{abs(row.impact):.1f} points {better}</b> per '
        f'12 minutes than in similar moments without them. The coach used them in close-game moments '
        f'<b>{row.trust:.0%}</b> of the time, {usage} than the typical substitute ({cut:.0%}). '
        f'Based on {row.minutes:,.0f} minutes over {row.games} games, {advice}</div>', unsafe_allow_html=True)

    tab_shots, tab_more = st.tabs(["Where the team shoots with them on", "More detail"])
    with tab_shots:
        hl_only = st.toggle("Only close-game moments", value=False)
        s = shots[(shots.reserve == row.player) & (shots.team == row.team)]
        if hl_only:
            s = s[s.leverage >= 1.5]
        if s.empty:
            st.info("No shots recorded for this choice.")
        else:
            m = st.columns(2)
            tile(m[0], f"{len(s):,}", "team shots while this player was on the court")
            tile(m[1], f"{s.made.mean():.0%}", "of those shots went in")
            court = alt.Chart(s).mark_circle(size=26, opacity=0.55).encode(
                x=alt.X("y_ft:Q", scale=alt.Scale(domain=[0, 50]), axis=None),
                y=alt.Y("x_ft:Q", scale=alt.Scale(domain=[0, 47]), axis=None),
                color=alt.Color("made:N", scale=alt.Scale(domain=[True, False], range=[BLUE, ORANGE]),
                                legend=alt.Legend(orient="top", title=None,
                                                  labelExpr="datum.value ? 'Made' : 'Missed'")),
                tooltip=[alt.Tooltip("area_detail:N", title="Area"), alt.Tooltip("type:N", title="Shot")])
            rim = alt.Chart(pd.DataFrame({"x": [25], "y": [5.25]})).mark_point(
                size=300, color=INK, filled=False).encode(x="x:Q", y="y:Q")
            st.altair_chart((court + rim).properties(height=420, width=450).configure_view(stroke=None),
                            width="content")
            st.caption("Looking down at half the court; the black ring is the basket.")
    with tab_more:
        b = bands[(bands.player == row.player) & (bands.team == row.team)]
        if not b.empty:
            br = b.iloc[0]
            st.markdown(f"**Compared with the player they usually replaced:** {br.rep_lev_lift:+.1f} points per 12 "
                        f"minutes (likely range {br.rep_lower:+.1f} to {br.rep_upper:+.1f}). This repeats poorly from "
                        f"one half of the season to the other, so treat it as background only.")
        st.markdown(f"**Minutes in close-game moments:** {row.hl_min:,.0f} of {row.minutes:,.0f}.")

    with st.expander("See every player in a table"):
        tbl = g.sort_values("impact", ascending=False)[["player", "team", "quadrant", "impact", "trust", "minutes", "games"]]
        st.dataframe(tbl.rename(columns={"player": "Player", "team": "Team", "quadrant": "What it suggests",
                                         "impact": "Team does better by (pts/12 min)",
                                         "trust": "Share of minutes in close-game moments", "minutes": "Minutes",
                                         "games": "Games"}).style.format(
            {"Team does better by (pts/12 min)": "{:+.1f}", "Share of minutes in close-game moments": "{:.0%}",
             "Minutes": "{:,.0f}"}), hide_index=True, width="stretch")
    try:
        st.page_link("app.py", label="Open the coach's detailed tool (more options, one team at a time)", icon="🔎")
    except Exception:  # page run on its own (e.g. in tests) has no app.py page to link to
        pass
