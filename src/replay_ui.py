"""Game replay tab: pick one of your team's games and see each bench call next to ours, GM view.

Reads deploy/<season>/replay (built by `python -m src.game_replay`). Presentation only:
the verdicts, picks and win-chance differences are computed and tested in src/game_replay.py.
"""

from pathlib import Path

import altair as alt
import numpy as np
import pandas as pd
import streamlit as st

from src import ui_style as ui

ROOT = Path(__file__).resolve().parents[1] / "deploy" / "2025-2026" / "scouting"  # every game, built by src.scouting
MATCH, OURS = "Coach matched our pick", "We'd send someone else"
REASON = {"rest": "rest a starter", "quarter_start": "start of the quarter", "timeout": "out of a timeout",
          "opponent_run": "during the other team's run", "foul_trouble": "starter in foul trouble"}


@st.cache_data
def load(version=None):
    """version: the data files' modified time, so a redeploy with new files never reuses old cached data."""
    if not (ROOT / "games.csv").exists():
        return None, None, None
    games = pd.read_csv(ROOT / "games.csv", dtype={"game_id": str})
    timeline = pd.read_csv(ROOT / "timeline.csv.gz", dtype={"game_id": str})
    subs = pd.read_csv(ROOT / "subs.csv.gz", dtype={"game_id": str})
    ot = timeline.groupby("game_id").period.max().gt(4)
    games = games.assign(overtime=games.game_id.map(ot).fillna(False).astype(bool))
    return games, timeline, subs


def period_clock(period, remaining):
    """Period and seconds left in it -> 'Q4 12:00' / 'OT 0:48' (a check-in at a quarter's start reads 12:00)."""
    p, left = int(period), int(remaining)
    name = f"Q{p}" if p <= 4 else ("OT" if p == 5 else f"OT{p - 4}")
    return f"{name} {left // 60}:{left % 60:02d}"


def game_label(g):
    ot = " · OT" if g.overtime else ""
    date = pd.Timestamp(g.date).strftime("%b %-d")
    return f"{g.away_team} {g.away_score} at {g.home_team} {g.home_score} · {date}{ot}"


def wp_at(tl, t):
    """Home win chance and score at elapsed time t (step function: holds until the next score)."""
    i = int(np.searchsorted(tl.elapsed.to_numpy(), t, side="right")) - 1
    return tl.iloc[max(i, 0)]


def chart(tl, calls, side, g, now=None):
    """The whole game's win chance for `side`, with that team's judged bench calls marked on the line."""
    flip = side == g.away_team
    d = tl.assign(wp=1 - tl.wp_home if flip else tl.wp_home, min=tl.elapsed / 60)
    end = float(d["min"].max())
    x = alt.X("min:Q", scale=alt.Scale(domain=[0, end], nice=False), title=None,
              axis=alt.Axis(values=[0, 12, 24, 36, 48], labelExpr="datum.value == 0 ? 'Tip-off' : "
                                                                   "'End Q' + (datum.value / 12)"))
    y = alt.Y("wp:Q", scale=alt.Scale(domain=[0, 1]), title=f"{side} win chance",
              axis=alt.Axis(format="%", values=[0, .5, 1]))
    half = alt.Chart(pd.DataFrame({"y": [.5]})).mark_rule(color=ui.MUTED, strokeDash=[4, 4]).encode(y="y:Q")
    line = alt.Chart(d).mark_line(interpolate="step-after", color=ui.NAVY, strokeWidth=2).encode(x=x, y=y)
    layers = [half, line]
    shown = calls[calls.verdict.isin(["match", "ours"])].copy()
    if not shown.empty:
        wp = np.array([wp_at(tl, e).wp_home for e in shown.elapsed])
        shown["wp"] = 1 - wp if flip else wp
        shown["min"] = shown.elapsed / 60
        shown["what"] = shown.verdict.map({"match": MATCH, "ours": OURS})
        shown["call"] = shown.player_in + " in for " + shown.player_out
        shown["pick"] = shown.our_pick.fillna("")
        layers.append(alt.Chart(shown).mark_point(filled=True, size=140, stroke="white", strokeWidth=1.5,
                                                  opacity=1).encode(
            x="min:Q", y="wp:Q",
            color=alt.Color("what:N", scale=alt.Scale(domain=[MATCH, OURS], range=[ui.BLUE, ui.ORANGE]),
                            legend=alt.Legend(orient="top", title=None, labelLimit=0)),
            tooltip=[alt.Tooltip("call:N", title="Coach"), alt.Tooltip("pick:N", title="Our pick")]))
    if now is not None:  # the bench call the user stepped to
        layers.append(alt.Chart(pd.DataFrame({"min": [now / 60]})).mark_rule(color=ui.GOLD, strokeWidth=3)
                      .encode(x="min:Q"))
    return ui.altair_theme(alt.layer(*layers).properties(height=260))


def call_line(c):
    """One short line per bench call: when, what the coach did, what we'd do, what it was worth."""
    margin = "tied" if c.margin == 0 else f"{'up' if c.margin > 0 else 'down'} {abs(c.margin)}"
    tag = REASON.get(c.reason)
    when = f"**{period_clock(c.period, c.remaining_seconds)}, {margin}**" + (f" · :gray-badge[{tag}]" if tag else "")
    did = f"{c.player_in} in for {c.player_out}"
    if c.verdict == "ours":
        worth = f" ({c.wp_diff * 100:+.1f} pts win chance)" if c.wp_diff >= 0.0005 else ""
        flag = " · on the season's rethink list" if getattr(c, "coach_rethink", False) else ""
        return f"- {when} · Coach: {did}{flag} · We'd send: **{c.our_pick}**{worth}"
    if c.verdict == "match":
        return f"- {when} · Coach: {did} · ✓ same as ours"
    return f"- {when} · Coach: {did} · no clear best option"


def step_view(tl, calls, side, g, state_key, widget_prefix):
    """Previous/Next through a team's bench calls in one game, marked on the win-chance line."""
    now = None
    if len(calls):
        key = f"{state_key}_step"
        st.session_state.setdefault(key, 0)
        st.session_state[key] = min(st.session_state[key], len(calls) - 1)

        def move(d):
            st.session_state[key] = min(max(st.session_state[key] + d, 0), len(calls) - 1)

        i = st.session_state[key]
        c = calls.iloc[i]
        now = c.elapsed
        score = wp_at(tl, now)
        mine_pts, opp_pts = (score.away_score, score.home_score) if side == g.away_team else \
            (score.home_score, score.away_score)
        opp = g.home_team if side == g.away_team else g.away_team
        with st.container(border=True):
            b = st.columns([1, 1, 5], vertical_alignment="center")
            b[0].button("◀ Previous", key=f"{widget_prefix}_prev", on_click=move, args=(-1,), disabled=i == 0,
                        width="stretch")
            b[1].button("Next ▶", key=f"{widget_prefix}_next", on_click=move, args=(1,),
                        disabled=i == len(calls) - 1, type="primary", width="stretch")
            b[2].markdown(f"**Bench call {i + 1} of {len(calls)}** · {side} {int(mine_pts)}, {opp} {int(opp_pts)}")
            st.markdown(call_line(c)[2:])
    st.altair_chart(chart(tl, calls, side, g, now), width="stretch")


def render(team, teams):
    st.markdown('<div class="section-tag">For the GM: review a real game</div>', unsafe_allow_html=True)
    st.markdown("## What if our tool had been on the bench?")
    subs_file = ROOT / "subs.csv.gz"
    games, timeline, subs = load(subs_file.stat().st_mtime if subs_file.exists() else None)
    if games is None:
        st.info("Replay data is missing. Run `python -m src.scouting` first.")
        return
    judged_by = subs[subs.verdict.isin(["match", "ours"])].groupby(["game_id", "team"]).size()
    per_game = judged_by.groupby(level="game_id").sum()
    if team:  # only the picked team's games, the ones with the most calls to review first
        games = games[(games.away_team == team) | (games.home_team == team)]
        k = [judged_by.get((g, team), 0) for g in games.game_id]
    else:
        k = games.game_id.map(per_game).fillna(0)
    order = games.assign(k=k).sort_values(["k", "date"], ascending=[False, False], kind="stable")
    labels = dict(zip(order.game_id, [game_label(g) for g in order.itertuples()]))
    c = st.columns([3, 1.3])
    gid = c[0].selectbox(f"Pick a {teams.get(team, team)} game" if team else "Pick a game",
                         list(labels), format_func=labels.get, key=f"rp_game_{team}",
                         help="Every game this season. The ones with the most calls to review are on top.")
    g = games.set_index("game_id").loc[gid]
    sides = [g.away_team, g.home_team]
    busiest = max(sides, key=lambda t: judged_by.get((gid, t), 0))
    side = c[1].segmented_control("Team", sides, default=team if team in sides else busiest,
                                  key=f"rp_side_{gid}") or busiest
    tl = timeline[timeline.game_id == gid].sort_values("elapsed", kind="stable").reset_index(drop=True)
    calls = subs[(subs.game_id == gid) & (subs.team == side)].sort_values("elapsed", kind="stable")

    matched, differ = calls[calls.verdict == "match"], calls[calls.verdict == "ours"]
    judged = len(matched) + len(differ)
    gain = differ.wp_diff.fillna(0).sum()
    if judged:
        ui.kpis([(f"{len(matched)} of {judged}", f"{side} bench calls that matched our pick",
                  f"{len(calls) - judged} other check-ins had no clear best option", ui.BLUE),
                 (f"{gain * 100:+.1f} pts", "win chance our picks would have added",
                  "A model estimate, one typical 4-minute stint per call, not a sure result", ui.ORANGE)])
    else:
        st.markdown(f"No {side} bench call in this game had a clear best option.")
    step_view(tl, calls, side, g, f"rp_{gid}_{side}", "rp")
    with st.expander(f"The calls we'd change ({len(differ)})", expanded=False):
        every = st.toggle("Show every bench call", key="rp_all")
        rows = calls if every else differ
        st.markdown("\n".join(call_line(x) for x in rows.itertuples()) if len(rows) else "None in this game.")
