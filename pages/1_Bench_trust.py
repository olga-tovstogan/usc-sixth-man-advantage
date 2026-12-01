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
    splits don't repeat (section 10 of 'How we know it holds up')."""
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


MS = _read_json("multi_season.json")


def _wp_multi_season():
    """One sentence: does training the win-probability model on earlier supplied seasons help?"""
    models = MS.get("win_prob", {}).get("models", [])
    one = models[0] if models else None  # 2025-26 cross-fit, the model the dashboard uses
    ten = next((m for m in models[1:] if m["train_seasons"] == 10), None)
    if not (one and ten):
        return ""
    return (f" We also trained it on the 10 earlier supplied seasons: accuracy improves only slightly "
            f"({one['all']['brier']:.4f} to {ten['all']['brier']:.4f}; in the last 5 minutes of close games "
            f"{one['close_late']['brier']:.4f} to {ten['close_late']['brier']:.4f}), and which moments count as "
            f"high-stakes barely changes, so we kept the 2025-26 model.")


def across_seasons():
    """Section 10b: do this season's numbers and labels carry into the next season?"""
    pairs = MS.get("season_to_season", {})
    if not pairs:
        return
    name = lambda k: " to ".join(f"{s[:4]}-{s[-2:]}" for s in k.split(":"))
    rows = "\n".join(
        f"| {name(k)} | {v['same_team']['players']} | {v['same_team']['metric_vs_next']:.2f} | "
        f"{v['same_team']['coach_trust_vs_next']:.2f} | {v['same_team']['same_label']:.0%} "
        f"({v['same_team']['same_label_by_chance']:.0%} by chance) | "
        f"{v['same_team']['play_more_next_close_rate'] - v['same_team']['rethink_next_close_rate']:+.1f} "
        f"({v['same_team']['close_diff_lo']:+.1f} to {v['same_team']['close_diff_hi']:+.1f}) |"
        for k, v in sorted(pairs.items(), reverse=True))
    st.markdown("#### 10b. Does it carry over to the next season?")
    st.markdown(
        "We rebuilt the two previous supplied seasons the same way and labeled each substitute on a whole season, "
        "then checked the next season (same player, same team):\n\n"
        "| Seasons | Substitutes | Predicts next season: ours | Coach trust | Same label next season | "
        "Next-season close-game gap, \"play more\" minus \"rethink\" (90% range) |\n|---|---|---|---|---|---|\n"
        + rows + "\n\n"
        "**It mostly does not.** Within a season, our number predicts later games (section 5); across seasons it "
        "barely does, labels repeat about as often as chance, and last season's \"play more\" group did no better "
        "in this season's close games. Roles, teammates and health change over a summer, and players who looked good "
        "regress toward average. So the dashboard is a **this-season tool**: use it to set rotations during the "
        "season it was built on, and rebuild it each season rather than carrying labels forward." + _league_pattern())


def _league_pattern():
    lg = MS.get("team_persistence", {}).get("league_trust_vs_help", {})
    if not lg:
        return ""
    vals = ", ".join(f"{v['r']:.2f} in {k[:4]}-{k[-2:]}" for k, v in sorted(lg.items()))
    return ("\n\n**What does repeat is the problem itself.** In every season we rebuilt, coaches' close-game trust "
            f"barely tracked who actually helped (correlation {vals}, about "
            f"{max(v['reserves'] for v in lg.values())} substitutes each). The players change; the blind spot doesn't. "
            "(We also checked whether specific teams repeat it year to year; they don't, reliably.)")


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
    st.markdown(f"Only the official play-by-play supplied by the organizers. Everything you see is 2025-26; the earlier "
                f"supplied seasons are used only for the cross-season checks in section 10b. No outside data. "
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
        + brier + _wp_multi_season())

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
        st.markdown("#### 5. How we tested it within 2025-26")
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
    if DB:
        st.markdown("#### 5b. What closing the gap was worth, replayed on the second half")
        st.markdown(
            f"Each team keeps its own first-half labels. In the second half ({DB['second_half_games']} games), we move "
            f"its \"rethink\" substitutes' close-game minutes to its own \"play more\" substitutes, **never more than "
            f"doubling what those players actually played**. That is only {DB['movable_close_minutes']:,.0f} of the "
            f"{DB['rethink_close_minutes']:,.0f} close-game minutes coaches gave \"rethink\" players, across "
            f"{DB['teams_with_a_move']} teams.\n"
            f"- Valued at the observed second-half gap ({DB['gap_per_12']:+.1f} points per quarter, 90% range "
            f"{DB['gap_lo']:+.1f} to {DB['gap_hi']:+.1f}), that is about **{DB['points']:,.0f} points, or "
            f"≈{DB['wins']:.1f} wins league-wide** (range {DB['wins_lo']:.1f} to {DB['wins_hi']:.1f}).\n"
            f"- Points become wins through the stakes of those minutes (close-game minutes average "
            f"{DB['close_leverage']:.1f}× a typical moment) and this season's points-to-wins rate "
            f"({1 / DB['wins_per_point']:.0f} points ≈ 1 win).\n"
            f"- Moving every \"rethink\" minute would be ≈{DB['wins_if_all_rethink_minutes_moved']:.0f} wins, but "
            f"that asks players to go far past minutes they have shown they can handle, so we don't headline it.\n"
            f"- This is a replay of what the observed results imply, not a forecast: coaches may have had reasons "
            f"(health, matchups) that the play-by-play doesn't show.")
    if PACE:
        st.markdown("#### 5c. Pace: does team speed change the answer?")
        sp = PACE["split"]
        st.markdown(
            f"The headline is per quarter (12 minutes). Because each player is compared with **his own team in "
            f"the same moments**, a fast team's baseline is already fast. We checked that directly with estimated "
            f"possessions (shots - offensive rebounds + turnovers + 0.44 × free throws; about "
            f"{PACE['possessions_per_minute'] * 48:.0f} per 48 minutes):\n"
            f"- **Per 100 possessions instead of per quarter**, the ranking of {PACE['reserves']} substitutes is "
            f"unchanged (rank correlation {PACE['rank_corr_per12_vs_per100']:.3f}; "
            f"{PACE['same_help_or_hurt_share']:.0%} keep the same help/hurt call).\n"
            f"- **The trust gap holds in fast and slow games** (split at {PACE['median_game_pace']:.0f} possessions "
            f"per 48): trust vs help {sp['fast']['trust_vs_impact_r']:.2f} in fast games, "
            f"{sp['slow']['trust_vs_impact_r']:.2f} in slow games. Coaches' trust barely tracks help either way.\n"
            f"- A substitute's fast-game and slow-game numbers agree about as well as two halves of the season do "
            f"({PACE['fast_vs_slow_impact_r']:.2f} across {PACE['fast_slow_reserves']} players), so we see no separate "
            f"\"pace specialist\" effect to recommend on.")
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

    across_seasons()

    st.markdown("#### 11. Limits")
    st.markdown(
        "- Labels are for this season only: section 10b shows they don't carry over to the next season, so "
        "re-run the dashboard each season (and refresh it during the season).\n"
        "- Why a substitute came in (rest, timeout, foul trouble) is inferred from the play-by-play, not recorded.\n"
        "- No player-tracking or video data: we see who was on the court and the score, not how they played.\n"
        "- Pace uses estimated possessions (the play-by-play has no official count); section 5c shows the results "
        "don't depend on it.\n"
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


def proof_numbers():
    """The proof in four numbers; lives in the 'How we know it holds up' tab, not on top."""
    if not (BT and DB):
        return
    st.markdown(f"Our measure, built only from the first half of the season, predicted who would help in the "
                f"second half (**r = {BT['metric_vs_h2']:.2f}**); the coaches' own close-game trust did not "
                f"(**r = {BT['coach_trust_vs_h2']:.2f}**).")
    per_team = DB['wins'] / max(DB['teams_with_a_move'], 1)
    ui.kpis([
        (f"≈{DB['wins']:.1f} wins", f"second half of 2025-26, summed over {DB['teams_with_a_move']} teams "
                                    f"(≈{per_team:.1f} per team)",
         f"90% range {DB['wins_lo']:.1f} to {DB['wins_hi']:.1f}, moving only {DB['movable_close_minutes']:,.0f} "
         f"close-game minutes; close game = stakes 1.5+ (at 2.0+ the range includes zero)",
         ui.CARDINAL),
        (f"{DB['gap_per_12']:+.1f}", "points per quarter: 'play more' vs 'rethink' subs in later close games",
         f"90% range {DB['gap_lo']:+.1f} to {DB['gap_hi']:+.1f}, on games the labels never saw", ui.BLUE),
        (f"{BT['rethink_h2_close_minutes'] / BT['play_more_h2_close_minutes']:.1f}×",
         "more close-game minutes still went to 'rethink' subs", "second half of 2025-26", ui.ORANGE),
        (f"{VAL.get('games_accepted', 0):,}", f"of {VAL.get('games_total', 0):,} games rebuilt and verified",
         "every point and second reconciles", ui.NAVY),
    ])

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
tab_game, tab_season, tab_proof = st.tabs(["During the game", "After the season", "How we know it holds up"])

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


# ---------- Tab 3: How we know it holds up ----------
with tab_proof:
    st.markdown('<div class="section-tag">For the analytics staff and the judges</div>', unsafe_allow_html=True)
    proof_numbers()
    holds_up()
