"""Guided story: are coaches trusting the right bench players in pressure moments?

Written for readers who know nothing about basketball. Reads only deploy/<season>/navya
(built by `python -m src.export_navya`).
Impact = leverage-weighted, opponent-adjusted context lift per 12 minutes, recomputed for the
active filters. Trust = share of the reserve's bench minutes at leverage >= 1.5.
"""

import json
import re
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
from src.label_layout import place_labels  # noqa: E402
from src import ui_style as ui  # noqa: E402
from src import replay_ui  # noqa: E402
from src import scouting_ui  # noqa: E402
from src.decision_value import moment_bands, wp_gain  # noqa: E402

ROOT = REPO / "deploy" / "2025-2026" / "navya"
PRIOR, MIN_MIN, MIN_GAMES = 480.0, 30.0, 5
MOMENT_MIN, MOMENT_GAMES = 15.0, 3  # a single moment has fewer minutes, so the bar is lower

# One calm palette: two highlight hues for the two quadrants that call for action, gray for the rest.
BLUE, ORANGE, GRAY, INK, INK2, MUTED, GRID = ui.BLUE, ui.ORANGE, ui.GRAY, ui.INK, ui.INK2, ui.MUTED, ui.GRID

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

st.set_page_config(page_title="Bench trust | Sixth Man Advantage", page_icon=":material/sports_basketball:", layout="wide")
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


ex, bands, roles = load()

# ---------- Shared header and team choice ----------
team_list = sorted(ex.team.unique())
qp_team = st.query_params.get("team")
@st.dialog("How to use it", width="large")
def how_to_use():
    g1, g2, g3, g4 = st.tabs(["Start", "The four tabs", "Words explained", "How we know"])
    with g1:
        st.markdown("**The problem.** When a game is close and nearly over, the coach picks which bench players go "
                    "in. Often they pick players the team does worse with, while better options sit. We call this the "
                    "**Bench Trust Gap**.\n\n"
                    "**How to use it.** 1. Pick your team at the top. 2. Start with the first tab, your plan before tip-off, then the second for the call to make right now. Every number "
                    "updates for your team.\n\n"
                    "**The three numbers at the top.** Wins the whole league leaves on the bench; how much better the "
                    "bench players we'd play more did than the ones we'd sit, in games our labels never saw; and "
                    "your own team's wins left on the bench.")
    with g2:
        st.markdown("**1 · Pregame card.** Your plan on one page: who to send in when a close game is going "
                    "your way, when you're behind, and who to hold back. Pick the next opponent to see how your "
                    "subs did against them. Download it for the bench.\n\n"
                    "**2 · Make the call live.** Set the minutes left and the score, rule out anyone hurt or tired, "
                    "and read the best bench player to send in now, with the win chance it adds. The opponent you "
                    "picked on the Pregame card shows at the top; the pick itself uses the whole season.\n\n"
                    "**3 · Watch a game.** One of your team's games, replayed. Press Next to step through each bench "
                    "call. The line is your team's chance of winning. Each dot is a substitution: blue = the "
                    "coach made the same call as our tool, orange = we'd have sent someone else. The numbers on "
                    "top say how often the coach matched us and what the changes were worth.\n\n"
                    "**4 · Plan the season.** Each dot is a bench player. Up = the team does better with them. "
                    "Right = the coach uses them more when it's close. The blue corner (top left) = play them more; "
                    "the orange corner (bottom right) = rethink their close-game minutes. The dashed line is the "
                    "typical bench player. Below the map, move minutes between players to see the wins it adds.")
    with g3:
        ui.glossary([
            ("Close-game moment", "The minutes where one basket can decide who wins: close score, little time left "
                                  "(the top eighth of moments by stakes)."),
            ("Win chance", "How likely a team is to win from this score with this much time left, from every "
                           "2025-26 game."),
            ("Points per quarter", "How many more points the team scores than it allows, per 12 minutes, with this "
                                   "player on, compared with similar moments without them."),
            ("Trust", "The share of a bench player's minutes the coach gives them in close-game moments."),
            ("Bench Trust Gap", "Close-game minutes going to bench players the team does worse with, while better "
                                "ones sit."),
        ])
        st.markdown(f"**Does your team do better with this player?** {HELP_IMPACT}\n\n"
                    f"**How much does the coach trust them?** {HELP_TRUST}")
    with g4:
        st.markdown("Every number uses only the supplied 2025-26 play-by-play. We adjust for how strong the "
                    "opponent was, and for small samples we pull estimates toward zero. The headline was checked on "
                    "the second half of the season using labels built from the first half only. These are "
                    "associations, not proof that one player caused a result.")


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
            shape="circle", size=300, color=ui.INK, filled=False).encode(x="x:Q", y="y:Q")
        st.altair_chart(ui.altair_theme((dots + rim).properties(height=380, width=405)), width="content")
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


def wins_txt(x):
    """Whole wins for coaches: 'about 9 wins', 'about 1 win', 'less than 1 win'."""
    n = int(abs(x) + 0.5)
    return "less than 1 win" if n == 0 else f"about {n} win{'s' if n != 1 else ''}"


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


ui.hero("Sixth Man Advantage · NBA 2025-26",
        "The Bench Trust Gap",
        "In the minutes that decide close games, coaches often send in the bench players their team does "
        "worse with. We show who should go in instead, and what it is worth in wins.")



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


UNTESTED = 30.0  # under this many close-game minutes this season, a pick is flagged as untested
CLEAR = 0.5  # points per quarter: below this a pick is a coin flip ("No clear best substitute"), on every tab


@st.cache_data
def close_minutes():
    """(team, player) -> close-game minutes (stakes 1.5+) this season, all bench stints."""
    return ex[ex.hl].groupby(["team", "player"]).minutes.sum().to_dict()


def tested_html(team_, player, short=False):
    m = close_minutes().get((team_, player), 0.0)
    if m < UNTESTED:
        return f'<span style="color:{ORANGE}"><b>Untested:</b> only {m:,.0f} close-game min</span>' if short else \
            f'<span style="color:{ORANGE}"><b>Untested:</b> only {m:,.0f} close-game minutes this season</span>'
    return f'{m:,.0f} close-game min' if short else f'Tested: {m:,.0f} close-game minutes this season'


def last_games(df, n=15):
    """Keep each team's last n games. Game ids run in date order within a season type; the order key puts
    play-in (5) after the regular season (2) and playoffs (4) last."""
    # ponytail: no game dates in the export, so the Cup final (6) sorts first and never counts as recent.
    gid = df.game_id.astype(str).str.zfill(10)
    key = gid.str[2].map({"6": 0, "2": 1, "5": 2, "4": 3}).astype(str) + gid.str[3:]
    recent = df.assign(_k=key).groupby("team")._k.transform(lambda k: k.isin(sorted(k.unique())[-n:]))
    return df[recent.values]


def rank_moments(sel):
    """Rank a team's substitutes on a slice of moments (same measure as the in-game card)."""
    if sel.empty:
        return pd.DataFrame()
    r = metric_summary(sel.assign(excess_points=sel.excess_adj.astype(float), minutes=sel.minutes.astype(float),
                                  matched=True, segment_id=sel.index.astype(str)),
                       prior_minutes=PRIOR, min_minutes=MOMENT_MIN, min_games=MOMENT_GAMES)
    return r[r.eligible & r.leverage_lift.notna()].sort_values("leverage_lift", ascending=False)


NO_DATA = "no data"
SHEET = [("Up big", "up 6 or more", ["Leading 6–15", "Leading 16+"]),
         ("Close", "within 5", ["Within 5"]),
         ("Down", "down 6 or more", ["Trailing 6–15", "Trailing 16+"])]
LINEUPS = [("Their starters are in", "3–5 starters"), ("Their bench is in", "0–2 starters")]


def first_sub(sel, team_):
    """The one substitute to send first on a slice of moments: best lift >= CLEAR (the live tab's bar), never a
    season 'rethink' player. Returns NO_DATA when nobody has enough minutes there (the caller may widen, as the
    live tab does), None when players have minutes but nobody clears the bar (a coin flip: don't widen)."""
    r = rank_moments(sel)
    if r.empty:
        return NO_DATA
    labels = season_labels()
    r = r[(r.leverage_lift >= CLEAR) & (r.player.map(lambda p: labels.get((team_, p))) != RETHINK)]
    return None if r.empty else r.iloc[0]


@st.cache_data
def pregame(team_):
    """Late-game call sheet: the first sub to send when up big / close / down, and who to hold back."""
    mo = load_moments()
    mine_mo = mo[mo.team == team_]
    late = mine_mo[mine_mo.phase.astype(str).str.startswith("Q4")]
    rows = []
    for name, when, bands in SHEET:
        pick, whole_game = first_sub(late[late.margin_band.isin(bands)], team_), False
        if pick is NO_DATA:  # too few 4th-quarter minutes in this spot: use the whole game, as the live tab widens
            pick, whole_game = first_sub(mine_mo[mine_mo.margin_band.isin(bands)], team_), True
        pick = None if pick is NO_DATA else pick
        rows.append((name, when, None if pick is None else (pick.player, float(pick.leverage_lift),
                                                          bool(pick.leverage_lower > 0), whole_game,
                                                          float(pick.matched_minutes))))
    mine = default_view()
    hold = mine[(mine.team == team_) & (mine.quadrant == RETHINK)].sort_values(
        "hl_min", ascending=False).player.head(3).tolist()
    return {"rows": rows, "hold": hold}


@st.cache_data
def matchup(team_, opp_):
    """Best sub vs the opponent's starters and vs its bench: in games against them if there are enough
    minutes, else the team's whole-season split vs any team's starters / bench."""
    mo = load_moments()
    mine_mo = mo[mo.team == team_]
    games, _, _ = scouting_ui.load()
    vs = set(games[((games.home_team == team_) & (games.away_team == opp_)) |
                   ((games.away_team == team_) & (games.home_team == opp_))].game_id) if games is not None else set()
    out = []
    for name, band in LINEUPS:
        pick = first_sub(mine_mo[mine_mo.game_id.astype(str).isin(vs) & (mine_mo.opponent_starter_band == band)], team_)
        used_opp = pick is not NO_DATA
        if pick is NO_DATA:
            pick = first_sub(mine_mo[mine_mo.opponent_starter_band == band], team_)
        pick = None if pick is NO_DATA else pick
        out.append((name, used_opp, None if pick is None else (pick.player, float(pick.leverage_lift),
                                                              bool(pick.leverage_lower > 0),
                                                              float(pick.matched_minutes))))
    return out


@st.cache_data
def entry_table(reason):
    """Per team: bench minutes after one kind of entry, and the team's points per quarter vs similar moments
    (same shrunk, leverage-weighted measure as everywhere else)."""
    d = ex[ex.entry_reason == reason]
    t = d.groupby("team").agg(minutes=("minutes", "sum"), le=("le", "sum"), lm=("lm", "sum"))
    t["pq"] = 12 * t["le"] / (t["lm"] + PRIOR)
    return t


hc = st.columns([1.35, 1.05, 2.2], vertical_alignment="bottom")
team = hc[0].selectbox("Pick your team", team_list,
                       index=team_list.index(qp_team if qp_team in team_list else "BOS"),
                       placeholder="Choose a team", format_func=lambda t: f"{TEAMS.get(t, t)} ({t})")
if hc[1].button("How to use it", icon=":material/help:", width="stretch", type="primary", key="how_to_use"):
    how_to_use()
ui.label("What it's worth")
league = []
_short = ["league-wide, better subs", "per quarter, better subs"]  # phone captions
if DB.get("wins"):
    # Range, not a point estimate: the game bootstrap's 90% range, in whole wins (navya, 2026-12-03).
    lo, hi = int(DB.get("wins_lo", DB["wins"]) + 0.5), int(DB.get("wins_hi", DB["wins"]) + 0.5)
    league = [(f"{lo} to {hi} wins", "League-wide, about this many, from giving close-game minutes to the right "
               "bench players", "", ui.NAVY),
              (f"{DB['gap_per_12']:+.0f} pts", "per quarter: the bench players we'd play more beat the ones we'd sit",
               "", ui.BLUE)]
if team:
    _mine = default_view()
    _mine = _mine[_mine.team == team]
    _w, _mv, _d, _t = wins_left(_mine)
    if _mv > 0:
        mine_tile = (f"+{int(_w + 0.5)} win{'s' if int(_w + 0.5) != 1 else ''}" if _w >= 0.5 else "Under 1 win", f"{TEAMS.get(team, team)}: left on the bench this season",
                     "", ui.ORANGE)
    else:
        mine_tile = ("0 wins", f"{TEAMS.get(team, team)}: left on the bench this season",
                     "", ui.GRAY)
    ui.kpis(league + [mine_tile], short=_short[:len(league)] + [f"{team}: left on the bench"])
elif league:
    ui.kpis(league, short=_short[:len(league)])
with st.container(key="main_tabs"):  # the key lets phones show shorter tab names (src/ui_style.py)
    tab_pre, tab_game, tab_replay, tab_season = st.tabs(["1 · Pregame card", "2 · Make the call live",
                                                         "3 · Watch a game", "4 · Plan the season"])
# 3: one number every tab points back to
_gap = wins_txt(_w) if team and _mv > 0 else None


def tie_back(text):
    if _gap:
        st.markdown(f'<p class="small">{text.format(gap=_gap, team=TEAMS.get(team, team))}</p>',
                    unsafe_allow_html=True)

# ---------- Tab 0: Game replay ----------
with tab_replay:
    tie_back("One game at a time: the {team} left {gap} on the bench this season, and this is where it comes from.")
    replay_ui.render(team, TEAMS)
    ui.next_step("<b>4 · Plan the season</b>: what better minutes are worth in wins.")

game_pick = None

# Opponent chosen on the Pregame card (widget key sc_opp), shown on the live tab as a label only.
_opp_pick = st.session_state.get("sc_opp")
live_opp = _opp_pick if _opp_pick in TEAMS and _opp_pick != team else None

# ---------- Tab 2: During the Game ----------
with tab_game:
    st.markdown('<div class="section-tag">For the coach, on the bench tonight</div>', unsafe_allow_html=True)
    st.markdown("## Who should check in right now?")
    tie_back("The {team} left {gap} on the bench this season. Getting this call right is how you win it back.")
    OPP = {"Any opponent lineup": None, "Their starters (3+ on court)": ["3–5 starters"],
           "Their bench (0–2 starters)": ["0–2 starters"]}
    with st.container(border=True):
        m = st.columns([1.2, 1.2, 1.1])
        minutes_left = m[0].slider("Minutes left in the game", 0.5, 48.0, 9.0, 0.5,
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
        return rank_moments(sel)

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
            # One voice with After the season: a substitute flagged "rethink" for the season is never the pick.
            season = season_labels()
            label_of = lambda p: season.get((team, p))  # noqa: E731
            used = rank.sort_values("matched_minutes", ascending=False).iloc[0]
            ok = rank[(rank.leverage_lift >= CLEAR) & (rank.player.map(label_of) != RETHINK)]
            top = rank.iloc[0]
            grid = load_grid()
            note = ""
            if top.leverage_lift >= CLEAR and label_of(top.player) == RETHINK:
                note = (f'<div class="detail small">{top.player} has done well in this spot, but not in close games '
                        f'over the season, so we don\'t lead with them.</div>')
            if ok.empty:
                best, solid, versus, gap = None, False, None, 0.0
                headline = "No clear best substitute here."
                reason = "Nobody has a clear edge in this spot. Go with matchups and who is fresh."
                # Say why the Pregame card can still name someone for this score: it pools the whole 4th quarter.
                row = next((r[2] for (_, _, bands_), r in zip(SHEET, pregame(team)["rows"]) if band in bands_), None)
                if phase[0].startswith("Q4") and row and row[0] not in out:
                    reason = (f"Nobody has a clear edge in exactly this spot. The Pregame card's pick for this score, "
                              f"{row[0]}, comes from the whole {'game' if row[3] else '4th quarter'}; at {state} "
                              f"they don't stand out. Go with matchups and who is fresh.")
            else:
                best = ok.iloc[0]
                game_pick = best.player
                solid = bool(best.leverage_lower > 0)
                headline = f"Best fit: {best.player}"
                # Compare with the most-used substitute if the pick beats them, else the next one below the pick,
                # so the win-chance number never reads negative for the player we recommend.
                below = rank[rank.leverage_lift < best.leverage_lift]
                vs = used if used.player in set(below.player) else below.iloc[0] if not below.empty else None
                versus, gap = (vs.player, best.leverage_lift - vs.leverage_lift) if vs is not None else (None, 0.0)
                style, _, _ = load_extras()
                srow = style[(style.team == team) & (style.player == best.player)]
                lean = ""
                if not srow.empty:
                    sr = srow.iloc[0]
                    off, dfn = sr.for_q - sr.team_for_q, sr.team_against_q - sr.against_q
                    lean = "" if max(off, dfn) < 0.5 else ", mostly on defense" if dfn >= off else ", mostly on offense"
                reason = f"Your team did {best.leverage_lift:+.1f} points per quarter with them in this spot{lean}."
            sure_tag, sure_col = ("Solid evidence", BLUE) if solid else ("Thin evidence", "#5b6478")
            lineup_txt = "any opponent lineup" if OPP[opp] is None else f"vs. {opp.split(' (')[0].lower()}"
            wp_html = ""
            if grid is not None and versus:
                _, dwp, _ = wp_gain(grid, margin, minutes_left * 60, gap)
                cls = "wp" if dwp >= 0 else "wp neg"
                wp_html = (f'<span class="{cls}">{dwp * 100:+.1f} percentage points of win chance</span>'
                           f'<span class="small">vs {versus}</span><br>')
            widen_note = (f' <span class="small">· not enough minutes in exactly this spot, so this uses '
                          f'{scope}</span>' if widened else "")
            tag_html = (f'<span class="tag" style="background:{sure_col}">{sure_tag}</span> '
                        f'<span class="small">{tested_html(team, best.player)}</span>' if best is not None else "")
            st.markdown(
                f'<div class="answer" style="--c:{BLUE if solid else "#5b6478"}">'
                f'<div class="ctx">{TEAMS.get(team, team)}{" vs " + live_opp if live_opp else ""} · {state} · '
                f'{lineup_txt}{widen_note}</div>'
                f'<div class="main">{headline}</div>{wp_html}'
                f'<div class="detail">{reason}</div>{note}'
                f'<div style="margin-top:.6rem">{tag_html}</div></div>', unsafe_allow_html=True)
            others = rank[rank.player != (best.player if best is not None else "")]
            others = others[(others.leverage_lift >= CLEAR) & (others.player.map(label_of) != RETHINK)].head(2)
            if len(rank) >= 3 and not others.empty:
                st.markdown('<p><b>Also good here:</b> ' + " · ".join(
                    f'{x.player} ({x.leverage_lift:+.1f}; {tested_html(team, x.player, True)})'
                    for x in others.itertuples()) + '</p>', unsafe_allow_html=True)
        elif team and moments is not None:
            st.info("Not enough bench minutes for this team to compare substitutes. Try another team.")

        if team and not rank.empty:
            # The pick never changes with the opponent: 3-4 games against one team give too few close minutes.
            st.markdown('<p class="small">' + (
                f"Same pick against any opponent: 3 or 4 games against {live_opp} are too few close minutes to "
                f"change it. For a thin read on {live_opp}, see <b>Against {TEAMS.get(live_opp, live_opp)}</b> on "
                "the Pregame card." if live_opp else
                "Pick tonight's opponent on <b>1 · Pregame card</b> to label this view. The pick stays the same: "
                "3 or 4 games against one team are too few close minutes to change it.") + '</p>',
                unsafe_allow_html=True)

    ui.next_step("<b>3 · Watch a game</b>: see these calls in a real game.")


# ---------- Tab 1: Pregame card ----------
with tab_pre:
    st.markdown('<div class="section-tag">For the coach, before tip-off</div>', unsafe_allow_html=True)
    st.markdown("## Your close-game list")
    tie_back("Your plan for winning back what the {team} left on the bench: {gap}.")
    if not team:
        st.info("Choose your team above to get the card.")
    elif load_moments() is None:
        st.info("The pregame card needs moments.parquet. Run `python -m src.export_navya` first.")
    else:
        card = pregame(team)
        name = TEAMS.get(team, team)
        opps = ["Not set"] + sorted(t for t in TEAMS if t != team)
        opp = st.selectbox("Next opponent", opps, key="sc_opp",
                           format_func=lambda t: t if t == "Not set" else f"{TEAMS.get(t, t)} ({t})")
        opp = None if opp == "Not set" else opp

        def tag(solid):
            return (f'<span class="tag" style="background:{BLUE if solid else "#5b6478"}">'
                    f'{"Solid" if solid else "Thin"} evidence</span>')

        st.markdown("#### Late-game call sheet")
        sheet = []
        for title, when, pick in card["rows"]:
            if pick is None:
                who, plain = "No clear first sub yet", "No clear first sub yet"
            else:
                p, v, solid, whole, mins = pick
                spot = "in this spot, any quarter" if whole else "in this spot in the 4th"
                who = f"<b>{p}</b> · {v:+.1f} per quarter · {mins:,.0f} min {spot} {tag(solid)}"
                plain = f"{p} ({v:+.1f} per quarter)"
            sheet.append((f"{title} ({when})", who, plain))
        st.markdown('<div class="verdict">' + "<br>".join(
            f'<b>{t}:</b> send {w}' if not w.startswith("No ") else f'<b>{t}:</b> {w}' for t, w, _ in sheet)
            + (f'<br><span class="small">Hold back in close games: {", ".join(card["hold"])}</span>'
               if card["hold"] else "") + '</div>', unsafe_allow_html=True)
        txt = (f"{name}: late-game call sheet (2025-26)\n\n" + "\n".join(f"{t}: {p}" for t, _, p in sheet) +
               (f"\nHold back in close games: {', '.join(card['hold'])}" if card["hold"] else ""))
        if opp:
            st.markdown(f"#### Against {TEAMS.get(opp, opp)}")
            lines_m = []
            for title, used_opp, pick in matchup(team, opp):
                if pick is None:
                    lines_m.append((f"<b>{title}:</b> no clear first sub yet", f"{title}: no clear first sub"))
                    continue
                p, v, solid, mins = pick
                src = (f"{mins:,.0f} min in games vs {opp}" if used_opp else
                       f"{mins:,.0f} min all season (too few vs {opp})")
                lines_m.append((f"<b>{title}:</b> send <b>{p}</b> · {v:+.1f} per quarter, {src} {tag(solid)}",
                                f"{title}: {p} ({v:+.1f} per quarter, {src})"))
            st.markdown('<div class="verdict">' + "<br>".join(h for h, _ in lines_m) + '</div>',
                        unsafe_allow_html=True)
            txt += f"\n\nAGAINST {opp}\n" + "\n".join(t for _, t in lines_m)
        st.download_button("Download printable card", txt, file_name=f"{team}_close_game_card.txt",
                           icon=":material/print:")
        scouting_ui.render(team, TEAMS, opp)

    ui.next_step("<b>2 · Make the call live</b>: the same advice, one moment at a time during the game.")


def more_runs(team_):
    """Runs and timeouts: how this team's subs did when sent in during a run or out of a timeout (whole season)."""
    bits = []
    for reason, what in (("opponent_run", "during the other team's run"), ("timeout", "out of a timeout")):
        t = entry_table(reason)
        if team_ in t.index:
            pq, lg = t.loc[team_, "pq"], t.pq.median()
            col = ORANGE if pq <= -0.5 else BLUE if pq >= 0.5 else INK2
            bits.append(f'subs sent in {what}: <b style="color:{col}">{pq:+.1f}</b> per quarter '
                        f'(typical team {lg:+.1f})')
    if bits:
        st.markdown("#### Runs and timeouts")
        st.markdown('<div class="verdict">Your ' + "; ".join(bits) + '. Below zero means your team did worse than '
                    'in similar moments, so think twice before a change there.</div>', unsafe_allow_html=True)


def more_fouls(team_):
    """Foul trouble: what the substitutes sent in for a starter in foul trouble cost (or gained) this season."""
    ft = entry_table("foul_trouble")
    if team_ not in ft.index:
        return
    m_ft, pq = ft.loc[team_, "minutes"], ft.loc[team_, "pq"]
    w = pq * m_ft / 12 * CHK.get("wins_per_point", float("nan"))
    rank_ft = int((ft.pq > pq).sum()) + 1
    advice = ("Your bench gives a lot back here, so consider leaving a starter with fouls in longer."
              if pq <= -0.5 else "Your bench holds up here, so sitting a starter with fouls costs little."
              if pq >= 0 else "A small cost: sitting a starter with fouls is a close call for your bench.")
    st.markdown("#### What foul trouble costs you")
    st.markdown(
        f'<div class="verdict">When a starter sat with foul trouble, your substitutes played '
        f'<b>{m_ft:,.0f} minutes</b>. Your team did <b>{pq:+.1f} points per quarter</b> vs similar moments '
        f'(typical team {ft.pq.median():+.1f}; you rank {rank_ft} of {len(ft)}). Over the season that is '
        f'<b>{wins_txt(w)} {"gained" if w >= 0 else "lost"}</b>. {advice}</div>', unsafe_allow_html=True)


# ---------- Tab 3: After the Season ----------
with tab_season:
    st.markdown('<div class="section-tag">For the general manager, planning rotations and the roster</div>',
                unsafe_allow_html=True)
    st.markdown("## Are your close-game minutes going to the right substitutes?")
    tie_back("Player by player: where the {team} left {gap} on the bench.")
    recent = st.radio("Games", ["Whole season", "Last 15 games"], horizontal=True,
                      help="Last 15 games shows recent form: each team's last 15 games.")
    f = ex.merge(roles[roles.bench_game_share >= 0.5][["team", "player"]], on=["team", "player"])
    if recent == "Last 15 games":
        f = last_games(f)

    g, cut = summarize(f)
    if g.empty:
        st.info("No substitute played at least 30 minutes across 5 games in this window.")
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
        # Name the team's own blue and orange dots: the same players the verdict below names (up to 3 each).
        examples = pd.concat([mine[mine.quadrant == RETHINK].nsmallest(3, "impact"),
                              mine[mine.quadrant == PLAY_MORE].nlargest(3, "impact")])
        if examples.empty:
            examples = mine.assign(a=mine.impact.abs()).nlargest(5, "a")
    else:
        point_layers = [alt.Chart(g).mark_circle(size=80, opacity=0.9, stroke="white", strokeWidth=1.5).encode(
            x=x_enc, y=y_enc, tooltip=tips, color=alt.Color("quadrant:N", scale=qscale, legend=None))]
        examples = pd.concat([g[g.quadrant == PLAY_MORE].nlargest(2, "impact"), g[g.quadrant == RETHINK].nsmallest(2, "impact")])
    # Name labels on translucent pills, placed so they never cover a dot or each other; a thin leader line
    # ties each pill to its dot. Labels that don't fit are left to the hover tooltip.
    name_col = "player" if team else "label"
    examples = examples.sort_values("impact", ascending=False)

    def name_labels(examples, width=1100, height=500, font=12.5):
        lab = place_labels(examples, "trust", "impact", name_col, (0, xmax), (ylo, yhi), width=width, height=height,
                           avoid=mine if team else examples)
        if lab.empty:
            return alt.Chart(pd.DataFrame({"x": []})).mark_point()
        leader = alt.Chart(lab).mark_rule(color=MUTED, strokeWidth=1, opacity=.8).encode(
            x=alt.X("trust:Q", scale=xs), y=alt.Y("impact:Q", scale=ys), x2="ax", y2="ay")
        pill = alt.Chart(lab).mark_rect(fill="white", fillOpacity=.88, stroke="#d8cbb5", cornerRadius=11).encode(
            x=alt.X("x0:Q", scale=xs), x2="x1", y=alt.Y("y0:Q", scale=ys), y2="y1")
        text_ = alt.Chart(lab).mark_text(align="left", baseline="middle", fontSize=font, fontWeight=600,
                                         color=INK).encode(x=alt.X("tx:Q", scale=xs), y=alt.Y("yc:Q", scale=ys),
                                                           text=f"{name_col}:N")
        return leader + pill + text_

    def league_map(narrow):
        if not narrow:
            labels = name_labels(examples)
            return ui.altair_theme(
                alt.layer(shade, rules, *point_layers[:-1], labels, point_layers[-1], *corners) if team else
                alt.layer(shade, rules, *point_layers, labels, *corners).properties(height=500))
        # Phones: no corner words (they collide at this width; a key sits under the chart), shorter axis
        # titles, and only the few names that matter: your top 2 Rethink and top 2 Play-more players.
        if team:
            few = pd.concat([mine[mine.quadrant == RETHINK].nsmallest(2, "impact"),
                             mine[mine.quadrant == PLAY_MORE].nlargest(2, "impact")])
            few = few if len(few) else examples.head(4)
        else:
            few = examples.head(4)
        labels = name_labels(few.sort_values("impact", ascending=False), width=320, height=380, font=11)
        enc = {"x": x_enc.title("Close-game share  →"), "y": y_enc.title("Team does better (pts/qtr)  →")}
        pts = [layer.encode(**enc) for layer in point_layers]
        return ui.altair_theme(alt.layer(shade, rules, *pts[:-1], labels, pts[-1]).properties(height=380))

    def narrow_map():
        st.altair_chart(league_map(True), width="stretch")
        st.markdown('<div class="quadkey"><div>↖ <b style="color:%s">%s</b></div><div>↗ %s</div>'
                    '<div>↙ %s</div><div>↘ <b style="color:%s">%s</b></div></div>'
                    % (BLUE, PLAY_MORE, KEEP, FINE, ORANGE, RETHINK), unsafe_allow_html=True)

    ui.by_width("league_map", lambda: st.altair_chart(league_map(False), width="stretch"), narrow_map)
    st.markdown('<p class="small">Tap or hover over a dot for details.</p>', unsafe_allow_html=True)

    if team and not (g.team == team).any():
        st.info("None of your substitutes has enough minutes in these games, so the player list below shows the "
                "whole league. Try the whole season.")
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
        if moved > 0:
            # Reconciles the share above with the minutes we move: the move is capped by the better options' room.
            why = (f'We would move {moved:,.0f} of the {donors.hl_min.sum():,.0f} close-game minutes that went to '
                   f'{", ".join(donors.player.head(3))}{" and others" if len(donors) > 3 else ""}, to '
                   f'{", ".join(takers.player.head(3))}: worth <b>{wins_txt(left)}</b>. Not more, because '
                   f'{"those players have" if len(takers) > 1 else "that player has"} played only '
                   f'{takers.hl_min.sum():,.0f} close-game minutes and we never more than double that.')
        else:
            why = "We don't see close-game minutes we would move on your bench with the evidence we have."
        bits.append(f'<span class="small">{why}</span>')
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
            safe = int(min(gr.hl_min, tr.hl_min))  # starts at the most we have evidence for (no more than doubling)
            mv = st.slider("Close-game minutes to move (season total)", 0, int(gr.hl_min), safe)
            dw = wins_from(mv, tr.impact - gr.impact)
            sign = "more" if dw >= 0 else "fewer"
            st.markdown(f'<div class="verdict">Moving <b>{mv}</b> close-game minutes from <b>{giver}</b> '
                        f'({gr.impact:+.1f} per quarter) to <b>{taker}</b> ({tr.impact:+.1f} per quarter): '
                        f'<b>{wins_txt(dw)} {sign}</b> over a season.</div>', unsafe_allow_html=True)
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
        tag = ("Solid evidence", BLUE) if ev.get((x.team, x.player), float("nan")) > 0 else ("Thin evidence", "#5b6478")
        return (f'<b>{verb} {x.player}</b> ({TEAMS.get(x.team, x.team)}, {x.impact:+.1f} per quarter, '
                f'{x.trust:.0%} of minutes in close games): <b>{wins_txt(w)} more</b> from {minutes:,.0f} close-game minutes taken from {vs_who} '
                f'<span class="tag" style="background:{tag[1]}">{tag[0]}</span>')

    moved_up = set()  # own-bench players listed under "Moves on your own bench"
    if team and (g.team == team).any():
        mine = g[g.team == team]
        donors = mine[mine.quadrant == RETHINK]
        d_imp = float((donors.impact * donors.hl_min).sum() / donors.hl_min.sum()) if donors.hl_min.sum() > 0 else None
        d_who = ", ".join(donors.sort_values("hl_min", ascending=False).player.head(2)) if d_imp is not None else ""
        worth = lambda x: wins_from(min(x.hl_min, donors.hl_min.sum()), x.impact - d_imp)  # noqa: E731
        own = mine[mine.quadrant == PLAY_MORE].sort_values("impact", ascending=False)
        if own.empty:
            own = mine[mine.quadrant == KEEP].sort_values("impact", ascending=False)
        if d_imp is not None and not own.empty:
            st.subheader("Moves on your own bench")
            # Each move alone, capped at doubling the player's own close-game minutes; moves are not additive.
            movers = [x for x in own.head(3).itertuples() if x.hl_min >= 1 and worth(x) >= 0.1]
            moved_up = {x.player for x in movers}
            moves = [move_line(x, "Move up in close games:", min(x.hl_min, donors.hl_min.sum()), d_imp, d_who)
                     for x in movers]
            st.markdown('<div class="verdict">' + ("<br>".join(moves) or
                        "No move on your own bench is worth 0.1 wins or more.") + '</div>', unsafe_allow_html=True)
        tgt = g[(g.quadrant == PLAY_MORE) & (g.team != team)].sort_values("impact", ascending=False)
        if d_imp is not None:
            tgt = tgt[[x.hl_min >= 1 and worth(x) >= 0.1 for x in tgt.itertuples()]].head(3)
        # Side questions, folded away so the page keeps to one decision (judge review, 2026-12-03).
        with st.expander("More: foul trouble, runs and timeouts, players on other teams"):
            if recent == "Whole season":
                more_fouls(team)
            more_runs(team)
            if d_imp is not None and not tgt.empty:
                st.markdown("#### Players to go after: underrated substitutes on other teams")
                st.markdown('<div class="verdict">' + "<br>".join(
                    move_line(x, "Target", min(x.hl_min, donors.hl_min.sum()), d_imp, d_who)
                    for x in tgt.itertuples()) + '</div>', unsafe_allow_html=True)
                st.markdown('<p class="small">Each line on its own, not added together. Minutes are capped at what '
                            'the player already handled in close games (we never more than double them). Value is '
                            'measured against their current team, so it may not carry over exactly to yours.</p>',
                            unsafe_allow_html=True)
            st.markdown('<p class="small">Runs, timeouts and foul trouble use the whole season.</p>',
                        unsafe_allow_html=True)
    else:
        tgt = g[g.quadrant == PLAY_MORE].sort_values("impact", ascending=False).head(3)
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
    rec_label = f"{game_pick} ({team})" if team and game_pick else None
    default = labels_list.index(rec_label) if rec_label in labels_list else 0
    pick = st.selectbox("Choose a substitute", order.label, index=default)
    row = g[g.label == pick].iloc[0]
    team_name = TEAMS.get(row.team, row.team)
    better = "better" if row.impact >= 0 else "worse"
    usage = "more" if row.trust >= cut else "less"
    ours = row.team == team
    advice = {PLAY_MORE: "we recommend giving this player more close-game minutes.",
              RETHINK: "we would look again at using this player when the game is close.",
              KEEP: ("your trust is well placed, and they can take more: see Moves on your own bench above."
                     if ours and row.player in moved_up else
                     "your trust looks well placed." if ours else "the coach's trust looks well placed."),
              FINE: "a smaller, lower-pressure role looks right for now."}[row.quadrant]
    color = QUAD_COLORS[row.quadrant] if row.quadrant in (PLAY_MORE, RETHINK) else "#5b6478"
    # Player card (layout from Hazel's prototype): numbers, one strength, one weakness, label and evidence.
    k = st.columns(3)
    k[0].metric("Team does better by", f"{row.impact:+.1f}", help=HELP_IMPACT)
    k[0].caption("points per quarter")
    k[1].metric("Bench minutes", f"{row.minutes:,.0f}")
    k[1].caption(f"over {row.games} games")
    k[2].metric("Close-game minutes", f"{row.hl_min:,.0f}", help=HELP_TRUST)
    k[2].caption(f"{row.trust:.0%} of their minutes (typical substitute: {cut:.0%})")
    style, _, _ = load_extras()
    srow = style[(style.team == row.team) & (style.player == row.player)]
    if not srow.empty:
        sr = srow.iloc[0]
        sides = {"Offense": sr.for_q - sr.team_for_q, "Defense": sr.team_against_q - sr.against_q}
        hi, lo = max(sides, key=sides.get), min(sides, key=sides.get)
        strength = (f"{hi}: {sides[hi]:+.1f} team points per quarter vs other substitutes"
                    if sides[hi] >= 0.5 else "No single strength stands out")
        weakness = (f"{lo}: {sides[lo]:+.1f} team points per quarter vs other substitutes"
                    if sides[lo] <= -0.5 else "No clear weakness")
        sw = st.columns(2)
        sw[0].markdown(f'<div class="verdict" style="border-left:4px solid {BLUE}"><b>Strength</b><br>{strength}'
                       f'</div>', unsafe_allow_html=True)
        sw[1].markdown(f'<div class="verdict" style="border-left:4px solid {ORANGE}"><b>Weakness</b><br>{weakness}'
                       f'</div>', unsafe_allow_html=True)
    tag = ("Solid evidence", BLUE) if ev.get((row.team, row.player), float("nan")) > 0 else ("Thin evidence", "#5b6478")
    st.markdown(
        f'<div class="verdict"><span class="tag" style="background:{color}">{row.quadrant}</span> '
        f'<span class="tag" style="background:{tag[1]}">{tag[0]}</span><br>'
        f'With <b>{row.player}</b> on the court, {"your team" if ours else "the " + team_name} did '
        f'<b>{abs(row.impact):.1f} points {better}</b> per quarter than in similar moments without them, and '
        f'{"you" if ours else "their coach"} used them in close games {usage} than the typical substitute: '
        f'{advice}</div>', unsafe_allow_html=True)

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

with tab_season:
    ui.next_step("Back to <b>1 · Pregame card</b> for the next game.")
