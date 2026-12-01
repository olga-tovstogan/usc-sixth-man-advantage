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
from src import ui_style as ui  # noqa: E402
from src.decision_value import moment_bands, wp_gain, STINT_MINUTES  # noqa: E402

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
ui.inject()


@st.cache_data
def load():
    ex = pd.read_csv(ROOT / "exposures.csv.gz")
    bands = pd.read_csv(ROOT / "bands.csv")
    roles = pd.read_csv(ROOT / "roles.csv")
    return ex, bands, roles


@st.cache_data
def load_extras():
    style = pd.read_csv(ROOT / "style.csv") if (ROOT / "style.csv").exists() else pd.DataFrame()
    trust_t = pd.read_csv(ROOT / "trust.csv") if (ROOT / "trust.csv").exists() else pd.DataFrame()
    return style, None, trust_t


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


@st.cache_data
def load_shots():
    path = ROOT / "shots.parquet"
    return pd.read_parquet(path) if path.exists() else pd.DataFrame()


def close_shot_map(row):
    """Drill-down only (idea credited to Kirsten): the team's close-game shots with this reserve on court.

    Close game = stakes 1.5+, as everywhere else. Context, not evidence: few shots per player, and our clutch
    splits don't repeat (docs/how_we_know_it_holds_up.md, section 10)."""
    shots = load_shots()
    if shots.empty:
        st.caption("Shot locations are not available.")
        return
    close = shots[shots.leverage >= 1.5]
    s = close[(close.reserve == row.player) & (close.team == row.team)]
    league = close.made.mean()
    m = st.columns(3)
    m[0].metric("Close-game shots", f"{len(s):,}", help="All of the team's shots while this player was on the court")
    m[1].metric("Made", f"{s.made.mean():.0%}" if len(s) else "n/a")
    m[2].metric("League, same moments", f"{league:.0%}")
    if len(s) < 50:
        st.warning(f"Only {len(s)} shots: too few to read anything into the pattern.", icon=":material/info:")
    if len(s):
        dots = alt.Chart(s).mark_circle(size=32, opacity=0.65).encode(
            x=alt.X("y_ft:Q", scale=alt.Scale(domain=[0, 50]), axis=None),
            y=alt.Y("x_ft:Q", scale=alt.Scale(domain=[0, 47]), axis=None),
            color=alt.Color("made:N", scale=alt.Scale(domain=[True, False], range=[ui.BLUE, ui.ORANGE]),
                            legend=alt.Legend(orient="top", title=None, labelExpr="datum.value ? 'Made' : 'Missed'")),
            tooltip=[alt.Tooltip("area_detail:N", title="Area"), alt.Tooltip("type:N", title="Shot")])
        rim = alt.Chart(pd.DataFrame({"x": [25], "y": [5.25]})).mark_point(
            shape="circle", size=300, color="#191919", filled=False).encode(x="x:Q", y="y:Q")
        st.altair_chart((dots + rim).properties(height=380, width=405), width="content")
    st.caption("2025-26, close-game moments only. These are the whole team's shots with this player on the court, "
               "not only their own. Shot location is context for the film room, not part of the rating: "
               "close-game splits don't repeat from one half of the season to the other.")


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












DV = _read_json("decision_value.json")
DB, PACE = DV.get("decision_backtest", {}), DV.get("pace", {})
VAL = _read_json("validation.json")


@st.cache_data
def load_grid():
    path = ROOT / "win_prob_grid.csv.gz"
    return pd.read_csv(path) if path.exists() else None


ui.hero("USC Sports Analytics · Sixth Man Advantage · NBA 2025-26 play-by-play",
        "The Bench Trust Gap",
        "When games get close, coaches hand the bench minutes to the wrong substitutes.")



@st.cache_data
def season_labels():
    """(team, player) -> quadrant in the default season view (regular substitutes, whole season)."""
    g, _ = summarize(ex.merge(roles[roles.bench_game_share >= 0.5][["team", "player"]], on=["team", "player"]))
    return dict(zip(zip(g.team, g.player), g.quadrant))


def default_view():
    """Season view with no filters (regular substitutes, whole season): the numbers the headline uses."""
    return summarize(ex.merge(roles[roles.bench_game_share >= 0.5][["team", "player"]], on=["team", "player"]))[0]


def wins_left(mine):
    """Move the team's 'rethink' close-game minutes to its 'play more' players (else 'trusted and helping'),
    never more than doubling the receivers' own close-game minutes. Returns (wins, minutes moved, donors, takers)."""
    donors = mine[mine.quadrant == RETHINK].sort_values("impact")
    takers = mine[mine.quadrant == PLAY_MORE].sort_values("impact", ascending=False)
    if takers.empty:
        takers = mine[mine.quadrant == KEEP].sort_values("impact", ascending=False)
    left, moved = 0.0, 0.0
    if not donors.empty and not takers.empty and CHK:
        take_imp = float((takers.impact * takers.minutes).sum() / takers.minutes.sum())
        room = float(takers.hl_min.sum())
        for d in donors.itertuples():
            step = min(d.hl_min, room - moved)
            if step <= 0:
                break
            moved += step
            left += wins_from(step, take_imp - d.impact)
    return left, moved, donors, takers


def wins_range(w):
    """90% range for a wins estimate.

    ponytail: scales by the backtest's observed gap range (play more vs rethink, games the labels never saw)
    instead of a per-team bootstrap; add a team-level bootstrap if judges ask for it."""
    if not DB or not DB.get("gap_per_12"):
        return float("nan"), float("nan")
    return w * DB["gap_lo"] / DB["gap_per_12"], w * DB["gap_hi"] / DB["gap_per_12"]


tc = st.columns([1.3, 2.7], vertical_alignment="bottom")
team = tc[0].selectbox("Your team", team_list, index=team_list.index(qp_team) if qp_team in team_list else None,
                       placeholder="Choose a team", format_func=lambda t: f"{TEAMS.get(t, t)} ({t})")
with tc[1].container(horizontal=True):
    if st.button("How to use this dashboard", icon=":material/help:"):
        how_to_use()
    st.markdown('<span class="small">Supplied 2025-26 play-by-play only · no outside data</span>',
                unsafe_allow_html=True)
if team:
    _mine = default_view()
    _mine = _mine[_mine.team == team]
    _w, _mv, _d, _t = wins_left(_mine)
    _lo, _hi = wins_range(_w)
    if _mv > 0:
        ui.kpis([(f"≈{_w:.1f} wins", f"lost to the Bench Trust Gap this season · {TEAMS.get(team, team)}",
                  f"90% range {_lo:.1f} to {_hi:.1f} · {_mv:,.0f} close-game minutes went to substitutes your team "
                  f"did worse with, when better options were on the bench", ui.CARDINAL)])
    else:
        ui.kpis([("≈0 wins", f"lost to the Bench Trust Gap this season · {TEAMS.get(team, team)}",
                  "We don't see close-game minutes we would move on your bench with the evidence we have", ui.NAVY)])
tab_game, tab_season = st.tabs(["During the game", "After the season"])

# ---------- Tab 1: During the Game ----------
with tab_game:
    st.markdown('<div class="section-tag">For the coach, on the bench tonight</div>', unsafe_allow_html=True)
    st.markdown("## Who should check in right now?")
    OPP = {"Any opponent lineup": None, "Their starters (3+ on court)": ["3–5 starters"],
           "Their bench (0–2 starters)": ["0–2 starters"]}
    with st.container(border=True):
        m = st.columns([1.2, 1.2, 1.1])
        minutes_left = m[0].slider("Minutes left in the game", 0.5, 48.0, 6.0, 0.5,
                                   help="Regulation clock. Overtime: use the minutes left in overtime.")
        margin = m[1].slider("Score (your team minus theirs)", -20, 20, -4, 1,
                             help="Negative = you are behind.")
        opp = m[2].selectbox("Their lineup on the floor", list(OPP), index=0,
                             help="Starters are usually a team's best players.")

    phase, band = moment_bands(minutes_left, margin)
    phase_label = {"Q4 late": "last 6 minutes", "Q4 early": "early 4th quarter", "Q3": "3rd quarter"}.get(
        phase[0], "1st half")
    state = f"{'up' if margin > 0 else 'down' if margin < 0 else 'tied'}{' ' + str(abs(margin)) if margin else ''}, " \
            f"{minutes_left:g} min left"

    def rank_for(filters):
        sel = moments[moments.team == team]
        for col, choice in filters:
            if choice and col in sel:
                sel = sel[sel[col].isin(choice)]
        if sel.empty:
            return pd.DataFrame()
        r = metric_summary(sel.assign(excess_points=sel.excess_adj.astype(float), minutes=sel.minutes.astype(float),
                                      matched=True, segment_id=sel.index.astype(str)),
                           prior_minutes=PRIOR, min_minutes=MOMENT_MIN, min_games=MOMENT_GAMES)
        return r[r.eligible & r.leverage_lift.notna()]

    rank, scope = pd.DataFrame(), ""
    if not team:
        st.markdown('<div class="answer"><div class="main">Choose your team above to get a recommendation.</div>'
                    '</div>', unsafe_allow_html=True)
    else:
        moments = load_moments()
        if moments is None:
            st.info("This recommendation needs moments.parquet. Run `python -m src.export_navya` first.")
        else:
            # Exact moment first; if this team has too few minutes there, widen one step at a time and say so.
            vs_opp = "" if not OPP[opp] else f", vs {opp.split(' (')[0].lower()}"
            tries = [([("phase", phase), ("margin_band", [band]), ("opponent_starter_band", OPP[opp])],
                      f"{phase_label}, {band.lower()}{vs_opp}"),
                     ([("phase", phase), ("margin_band", [band])], f"{phase_label}, {band.lower()}, any opponent lineup"),
                     ([("margin_band", [band])], f"{band.lower()}, any time"),
                     ([], "all bench minutes")]
            for filters, label in tries:
                rank = rank_for(filters)
                if not rank.empty:
                    scope = label
                    break
            widened = scope != tries[0][1]
        if not rank.empty:
            out = st.multiselect("Not available tonight", sorted(rank.player),
                                 placeholder="Rule out anyone injured, in foul trouble or tired")
            rank = rank[~rank.player.isin(out)]
            if rank.empty:
                st.info("Everyone with enough minutes in this moment is ruled out.")
        if not rank.empty:
            rank = rank.sort_values("leverage_lift", ascending=False).copy()
            # Season label (default season view) so this tab can't silently contradict After the Season.
            season = season_labels()
            label_of = lambda p: season.get((team, p))  # noqa: E731
            best = rank.iloc[0]
            used = rank.sort_values("matched_minutes", ascending=False).iloc[0]
            grid = load_grid()
            clear_edge = best.leverage_lift >= 0.5  # under half a point per quarter = no real difference
            solid = clear_edge and best.leverage_lower > 0
            sure_tag, sure_col = ("Solid evidence", BLUE) if solid else ("Thin evidence", "#6f6e69")
            versus, gap = None, 0.0
            if not clear_edge:
                headline = "No clear best substitute in this moment."
                detail = (f"Nobody on your bench has helped here by more than half a point per quarter "
                          f"(best: {best.player}, {best.leverage_lift:+.1f}). The data can't separate them, so go "
                          f"with matchups and who is fresh.")
            elif best.player == used.player:
                second = rank.iloc[1] if len(rank) > 1 else None
                headline = f"Best fit for this moment: {best.player}".rstrip(".") + "."
                if second is not None:
                    gap, versus = best.leverage_lift - second.leverage_lift, second.player
                detail = (f"Already your most-used substitute here. Your team did {best.leverage_lift:+.1f} points "
                          f"per quarter with them vs similar moments without them.")
            else:
                headline = f"Best fit for this moment: {best.player}, ahead of {used.player}".rstrip(".") + "."
                gap, versus = best.leverage_lift - used.leverage_lift, used.player
                detail = (f"You've used {used.player} most in this spot ({used.matched_minutes:,.0f} minutes, "
                          f"{used.leverage_lift:+.1f} per quarter); your team did better with {best.player} "
                          f"({best.leverage_lift:+.1f}).")
            season_note = ""
            if clear_edge and label_of(best.player) == RETHINK:
                alt_rows = rank[(rank.player != best.player) & (rank.player.map(label_of) != RETHINK)
                                & (rank.leverage_lift >= 0.5)]
                nxt = (f" Next-best option not flagged for the season: <b>{alt_rows.iloc[0].player}</b> "
                       f"({alt_rows.iloc[0].leverage_lift:+.1f} here)." if not alt_rows.empty else
                       " No other substitute has a clear edge here.")
                season_note = (f'<div class="detail">Heads-up: over all close-game minutes this season, '
                               f'{best.player} is in <b>"{RETHINK}"</b>. This spot has far fewer minutes than the '
                               f'season view, so treat it as a matchup lean.{nxt}</div>')
            wp_html = ""
            if grid is not None and versus:
                # ponytail: gap range treats the two players' ranges as independent; bootstrap the pair if it matters.
                vrow = rank[rank.player == versus].iloc[0]
                half = np.hypot((best.leverage_upper - best.leverage_lower) / 2,
                                (vrow.leverage_upper - vrow.leverage_lower) / 2)
                wp_now, dwp, pts = wp_gain(grid, margin, minutes_left * 60, gap)
                lo, hi = (wp_gain(grid, margin, minutes_left * 60, x)[1] for x in (gap - half, gap + half))
                cls = "wp" if dwp >= 0 else "wp neg"
                window = min(STINT_MINUTES, minutes_left)
                wp_html = (f'<span class="{cls}">{dwp * 100:+.1f} percentage points of win chance</span>'
                           f'<span class="small">90% range {lo * 100:+.1f} to {hi * 100:+.1f} · vs {versus}, over '
                           f'the next {window:.1f} minutes · ≈{pts:+.1f} points · your chance to win now '
                           f'≈{wp_now:.0%}</span><br>')
            widen_note = (f'<br><span class="small">Not enough of your minutes in exactly this spot, so this uses '
                          f'<b>{scope}</b>.</span>' if widened else "")
            lab = label_of(best.player)
            lab_html = f' <span class="small">· Season view: {lab}</span>' if clear_edge and lab else ""
            sure_txt = ("The whole 90% range is above zero." if solid else
                        "The 90% range crosses zero: a lean, not a lock. Check the film." if clear_edge else
                        "Every option is close to zero here.")
            st.markdown(
                f'<div class="answer" style="--c:{sure_col if not solid else BLUE}">'
                f'<div class="ctx">{TEAMS.get(team, team)} · {state} · {scope}</div>'
                f'<div class="main">{headline}</div>{wp_html}'
                f'<div class="detail">{detail}</div>{season_note}'
                f'<div style="margin-top:.6rem"><span class="tag" style="background:{sure_col}">{sure_tag}</span> '
                f'<span class="small">{sure_txt}</span>{lab_html}{widen_note}</div></div>', unsafe_allow_html=True)

            style, _, _ = load_extras()
            srow = style[(style.team == team) & (style.player == best.player)]
            if not srow.empty and clear_edge:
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
                st.markdown(f'<p><b>Why {best.player}:</b> {why} <span class="small">(all bench minutes this '
                            f'season)</span></p>', unsafe_allow_html=True)

            with st.expander(f"Every option in this spot ({len(rank)} substitutes)"):
                rank["side"] = np.where(rank.leverage_lift >= 0, "better", "worse")
                base = alt.Chart(rank).encode(y=alt.Y("player:N", sort=rank.player.tolist(), title=None,
                                                      axis=alt.Axis(labelFontSize=13, labelLimit=220, labelColor=INK)))
                rng = base.mark_rule(strokeWidth=3, color=GRAY).encode(
                    x=alt.X("leverage_lower:Q", title="Your team does better with them here (points per quarter) →",
                            axis=alt.Axis(format="+.0f", tickMinStep=1)), x2="leverage_upper:Q")
                dots = base.mark_circle(size=150, opacity=1, stroke="white", strokeWidth=1.5).encode(
                    x="leverage_lift:Q",
                    color=alt.Color("side:N", scale=alt.Scale(domain=["better", "worse"], range=[BLUE, ORANGE]), legend=None),
                    tooltip=[alt.Tooltip("player:N", title="Player"),
                             alt.Tooltip("leverage_lift:Q", format="+.1f", title="Points per quarter"),
                             alt.Tooltip("leverage_lower:Q", format="+.1f", title="90% range: low"),
                             alt.Tooltip("leverage_upper:Q", format="+.1f", title="90% range: high"),
                             alt.Tooltip("matched_minutes:Q", format=",.0f", title="Minutes in this spot"),
                             alt.Tooltip("games:Q", title="Games")])
                zero = alt.Chart(pd.DataFrame({"x": [0]})).mark_rule(color=MUTED, strokeDash=[4, 4]).encode(x="x:Q")
                st.altair_chart(ui.altair_theme(alt.layer(zero, rng, dots).properties(height=max(200, 36 * len(rank)))),
                                width="stretch")
                st.markdown('<p class="small">Dot = best estimate. Gray line = 90% range. A line crossing the dashed '
                            'zero line means we can\'t tell whether that player helps or hurts here.</p>',
                            unsafe_allow_html=True)
        elif team and moments is not None:
            st.info("Not enough bench minutes for this team to compare substitutes. Try another team.")
        st.markdown(f'<p class="small">How the win-probability number works: the gap between the two substitutes '
                    f'(points per quarter, same measure as the season view) times the next {STINT_MINUTES:g} minutes '
                    f'(a typical bench stretch), valued at what one point is worth in this exact score and time, '
                    f'from a win-probability model fit on 2025-26 games only. The range comes from the two players\' 90% '
                    f'ranges. "Best fit for this moment" uses only this spot\'s minutes, so it can differ from the '
                    f'season label in After the season.</p>', unsafe_allow_html=True)


# ---------- Tab 2: After the Season ----------
with tab_season:
    st.markdown('<div class="section-tag">For the general manager, planning rotations and the roster</div>',
                unsafe_allow_html=True)
    st.markdown("## Are your close-game minutes going to the right substitutes?")
    filt = st.expander("Narrow the season (optional)", icon=":material/tune:")
    c = filt.columns(4)
    comp = c[0].selectbox("Part of the season", ["Whole season", "Regular Season", "Playoffs"])
    reason = c[1].selectbox("Why the substitute came in", list(REASONS))
    unit = c[2].selectbox("Who else was on the court", ["Anyone", "Mixed with starters", "Only substitutes"])
    b2b = c[3].selectbox("Rest", ["All games", "Second game in two nights", "Rested games"])
    primary = filt.toggle("Only regular substitutes", value=True,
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
    st.markdown("### The league map: each dot is one substitute")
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
    chart = ui.altair_theme(alt.layer(shade, rules, *point_layers, labels, *corners).properties(height=500))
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
        left, moved, donors, takers = wins_left(mine)
        wc = st.columns([1, 2])
        tile(wc[0], f"≈ {left:.1f}", "wins lost to your Bench Trust Gap with these filters (your team, full season)")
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

    # Turn "play more" into moves with a size: your own first, then targets on other teams.
    _, _, trust_t = load_extras()
    ev = trust_t.set_index(["team", "player"]).leverage_lower if not trust_t.empty else pd.Series(dtype=float)

    def move_line(x, verb, minutes, vs_impact, vs_who):
        w = wins_from(minutes, x.impact - vs_impact)
        lo, hi = wins_range(w)
        tag = ("Solid evidence", BLUE) if ev.get((x.team, x.player), float("nan")) > 0 else ("Thin evidence", "#6f6e69")
        return (f'<b>{verb} {x.player}</b> ({TEAMS.get(x.team, x.team)}, {x.impact:+.1f} per quarter, '
                f'{x.trust:.0%} of minutes in close games): about <b>{w:.1f} wins</b> (90% range {lo:.1f} to '
                f'{hi:.1f}) from {minutes:,.0f} close-game minutes taken from {vs_who} '
                f'<span class="tag" style="background:{tag[1]}">{tag[0]}</span>')

    if team and (g.team == team).any():
        mine = g[g.team == team]
        donors = mine[mine.quadrant == RETHINK]
        d_imp = float((donors.impact * donors.hl_min).sum() / donors.hl_min.sum()) if donors.hl_min.sum() > 0 else None
        d_who = ", ".join(donors.sort_values("hl_min", ascending=False).player.head(2)) if d_imp is not None else ""
        own = mine[mine.quadrant == PLAY_MORE].sort_values("impact", ascending=False)
        if own.empty:
            own = mine[mine.quadrant == KEEP].sort_values("impact", ascending=False)
        if d_imp is not None and not own.empty:
            st.subheader("Moves on your own bench")
            # Each move alone, capped at doubling the player's own close-game minutes; moves are not additive.
            st.markdown('<div class="verdict">' + "<br>".join(
                move_line(x, "Move up in close games:", min(x.hl_min, donors.hl_min.sum()), d_imp, d_who)
                for x in own.head(3).itertuples() if x.hl_min >= 1) + '</div>', unsafe_allow_html=True)
        tgt = g[(g.quadrant == PLAY_MORE) & (g.team != team)].sort_values("impact", ascending=False).head(5)
        if d_imp is not None and not tgt.empty:
            st.subheader("Players to go after: underrated substitutes on other teams")
            st.markdown('<div class="verdict">' + "<br>".join(
                move_line(x, "Target", min(x.hl_min, donors.hl_min.sum()), d_imp, d_who)
                for x in tgt.itertuples() if x.hl_min >= 1) + '</div>', unsafe_allow_html=True)
            st.markdown('<p class="small">Each line on its own, not added together. Minutes are capped at what the '
                        'player already handled in close games (we never more than double them). Value is measured '
                        'against their current team, so it may not carry over exactly to yours.</p>',
                        unsafe_allow_html=True)
    else:
        tgt = g[g.quadrant == PLAY_MORE].sort_values("impact", ascending=False).head(5)
        if not tgt.empty:
            st.subheader("Underrated substitutes")
            st.markdown('<div class="verdict">' + "<br>".join(
                f'<b>{x.player}</b> ({TEAMS.get(x.team, x.team)}): {x.impact:+.1f} per quarter, but in close games '
                f'only {x.trust:.0%} of their minutes' for x in tgt.itertuples()) + '</div>', unsafe_allow_html=True)
            st.markdown('<p class="small">Choose your team to see what each move is worth in wins.</p>',
                        unsafe_allow_html=True)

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

    with st.expander(f"Where your team shot in close games with {row.player} on the court"):
        close_shot_map(row)

    with st.expander("See every player in a table"):
        tbl = g.sort_values("impact", ascending=False)[["player", "team", "quadrant", "impact", "trust", "minutes", "games"]]
        st.dataframe(tbl.rename(columns={"player": "Player", "team": "Team", "quadrant": "What it suggests",
                                         "impact": "Team does better by (points per quarter)",
                                         "trust": "Share of minutes in close-game moments", "minutes": "Minutes",
                                         "games": "Games"}).style.format(
            {"Team does better by (points per quarter)": "{:+.1f}", "Share of minutes in close-game moments": "{:.0%}",
             "Minutes": "{:,.0f}"}), hide_index=True, width="stretch")
