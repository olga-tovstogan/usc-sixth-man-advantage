"""Game replay tab: scrub or play a real close game and see every bench call next to ours.

Reads deploy/<season>/replay (built by `python -m src.game_replay`). Presentation only:
the verdicts, picks and win-chance differences are computed and tested in src/game_replay.py.
"""

from html import escape
from pathlib import Path

import altair as alt
import numpy as np
import pandas as pd
import streamlit as st

from src import ui_style as ui

ROOT = Path(__file__).resolve().parents[1] / "deploy" / "2025-2026" / "replay"
MATCH, OURS, NO_EDGE, NO_READ = "Coach matched our pick", "We'd send someone else", \
    "No clear edge either way", "Not enough history"
VERDICT_LABEL = {"match": MATCH, "ours": OURS, "no_edge": NO_EDGE, "no_read": NO_READ}
VERDICT_COLOR = {MATCH: ui.BLUE, OURS: ui.ORANGE, NO_EDGE: ui.GRAY, NO_READ: "#dcdad2"}
VERDICT_SHAPE = {MATCH: "circle", OURS: "diamond", NO_EDGE: "circle", NO_READ: "circle"}
REASON = {"rest": "rest a starter", "quarter_start": "start of the quarter", "timeout": "out of a timeout",
          "opponent_run": "during the other team's run", "foul_trouble": "starter in foul trouble"}
TICK_SECONDS, TICK_STEP = 0.45, 2

CSS = f"""
<style>
.sb {{display:grid;grid-template-columns:1fr auto 1fr;align-items:center;gap:1rem;padding:1.1rem 1.4rem;
  border-radius:18px;background:linear-gradient(120deg,{ui.NAVY} 0%,#1f2f57 55%,{ui.CARDINAL} 130%);
  color:#fff;box-shadow:0 10px 30px rgba(20,33,61,.25);}}
.sb .tm {{display:flex;flex-direction:column;}}
.sb .tm.r {{align-items:flex-end;text-align:right;}}
.sb .ab {{font:800 .8rem/1 Inter,sans-serif;letter-spacing:.14em;opacity:.75;}}
.sb .nm {{font:700 1.05rem/1.2 "Plus Jakarta Sans",Inter,sans-serif;margin-top:.15rem;}}
.sb .pts {{font:800 3.1rem/1 "Plus Jakarta Sans",Inter,sans-serif;font-variant-numeric:tabular-nums;margin-top:.3rem;}}
.sb .mid {{text-align:center;}}
.sb .clk {{font:800 1.5rem/1 Inter,sans-serif;font-variant-numeric:tabular-nums;color:{ui.GOLD};}}
.sb .lbl {{font:600 .72rem/1 Inter,sans-serif;letter-spacing:.12em;opacity:.7;margin-top:.35rem;}}
.wpbar {{grid-column:1 / -1;display:flex;height:12px;border-radius:99px;overflow:hidden;background:#ffffff22;}}
.wpbar div {{transition:width .35s ease;}}
.wpl {{grid-column:1 / -1;display:flex;justify-content:space-between;font:600 .85rem Inter,sans-serif;
  margin-top:-.55rem;opacity:.92;}}
.feed {{display:flex;flex-direction:column;gap:.55rem;}}
.call {{border:1px solid {ui.GRID};border-left:5px solid var(--c);border-radius:12px;padding:.6rem .8rem;
  background:#fff;animation:pop .35s ease;}}
.call .top {{display:flex;justify-content:space-between;font:600 .75rem Inter,sans-serif;color:{ui.MUTED};
  letter-spacing:.04em;}}
.call .who {{font:600 .98rem/1.35 Inter,sans-serif;color:{ui.INK};margin-top:.2rem;}}
.call .small {{font:500 .78rem Inter,sans-serif;color:{ui.MUTED};}}
.call .alt {{font:500 .9rem/1.35 Inter,sans-serif;color:{ui.INK2};margin-top:.15rem;}}
.call .gain {{display:inline-block;font:800 .85rem Inter,sans-serif;color:#fff;background:{ui.ORANGE};
  border-radius:99px;padding:.1rem .55rem;margin-left:.3rem;}}
.call.now {{box-shadow:0 0 0 3px {ui.GOLD}88;}}
.tmchip {{display:inline-block;font:800 .7rem Inter,sans-serif;letter-spacing:.08em;color:#fff;
  background:{ui.NAVY};border-radius:6px;padding:.08rem .4rem;margin-right:.35rem;}}
.legend {{display:flex;flex-wrap:wrap;gap:1rem;font:500 .85rem Inter,sans-serif;color:{ui.INK2};margin:.2rem 0 .4rem;}}
.legend span::before {{content:"";display:inline-block;width:11px;height:11px;margin-right:.35rem;
  background:var(--c);border-radius:var(--r);vertical-align:-1px;transform:var(--t);}}
@keyframes pop {{from {{opacity:0;transform:translateY(-6px);}} to {{opacity:1;transform:none;}}}}
</style>
"""


@st.cache_data
def load():
    if not (ROOT / "games.csv").exists():
        return None, None, None
    games = pd.read_csv(ROOT / "games.csv", dtype={"game_id": str})
    timeline = pd.read_csv(ROOT / "timeline.csv.gz", dtype={"game_id": str})
    subs = pd.read_csv(ROOT / "subs.csv", dtype={"game_id": str})
    return games, timeline, subs


def clock(elapsed):
    """Elapsed game seconds -> 'Q4 2:28' / 'OT1 0:48' (end of a period reads 0:00)."""
    e = int(elapsed)
    if e <= 2880:
        p = max(1, -(-e // 720))
        left = p * 720 - e
        name = f"Q{p}"
    else:
        k = -(-(e - 2880) // 300)
        left = 2880 + k * 300 - e
        name = f"OT{k}" if k > 1 else "OT"
    return f"{name} {left // 60}:{left % 60:02d}"


def period_clock(period, remaining):
    """Period and seconds left in it -> 'Q4 12:00' / 'OT 0:48' (a check-in at a quarter's start reads 12:00)."""
    p, left = int(period), int(remaining)
    name = f"Q{p}" if p <= 4 else ("OT" if p == 5 else f"OT{p - 4}")
    return f"{name} {left // 60}:{left % 60:02d}"


def game_label(g):
    ot = " · OT" if g.overtime else ""
    date = pd.Timestamp(g.date).strftime("%b %-d")
    return (f"{g.away_team} {g.away_score} at {g.home_team} {g.home_score} · {date}{ot} · "
            f"{g.lead_changes} lead changes")


def wp_at(tl, t):
    """Home win chance and score at elapsed time t (step function: holds until the next score)."""
    i = int(np.searchsorted(tl.elapsed.to_numpy(), t, side="right")) - 1
    return tl.iloc[max(i, 0)]


def scoreboard(g, row, t, teams, final):
    home_wp = float(row.wp_home)
    lbl = "FINAL" if final else "WIN CHANCE NOW"
    return (f'<div class="sb">'
            f'<div class="tm"><span class="ab">{g.away_team} · AWAY</span>'
            f'<span class="nm">{escape(teams.get(g.away_team, g.away_team))}</span>'
            f'<span class="pts">{int(row.away_score)}</span></div>'
            f'<div class="mid"><div class="clk">{"FINAL" if final else clock(t)}</div>'
            f'<div class="lbl">{escape(g.data_set.replace("NBA 2025-2026 ", ""))}</div></div>'
            f'<div class="tm r"><span class="ab">HOME · {g.home_team}</span>'
            f'<span class="nm">{escape(teams.get(g.home_team, g.home_team))}</span>'
            f'<span class="pts">{int(row.home_score)}</span></div>'
            f'<div class="wpbar"><div style="width:{(1 - home_wp) * 100:.1f}%;background:{ui.GOLD}"></div>'
            f'<div style="width:{home_wp * 100:.1f}%;background:#ffffffcc"></div></div>'
            f'<div class="wpl"><span>{g.away_team} {(1 - home_wp) * 100:.0f}%</span><span>{lbl}</span>'
            f'<span>{g.home_team} {home_wp * 100:.0f}%</span></div></div>')


def chart(tl, calls, t, end, side, g):
    """Win chance for `side` up to time t; bench calls as markers on the line; x fixed to the whole game."""
    flip = side == g.away_team
    played = tl[tl.elapsed <= t].copy()
    if played.empty:
        played = tl.iloc[[0]].copy()
    played["wp"] = 1 - played.wp_home if flip else played.wp_home
    # extend the step to the playhead so the line reaches "now"
    played = pd.concat([played, played.iloc[[-1]].assign(elapsed=t)])
    played["min"] = played.elapsed / 60
    played["hi"], played["lo"] = played.wp.clip(lower=0.5), played.wp.clip(upper=0.5)
    played["score"] = [f"{a}-{h}" for a, h in zip(played.away_score, played.home_score)]
    x = alt.X("min:Q", scale=alt.Scale(domain=[0, end / 60], nice=False), title=None,
              axis=alt.Axis(values=[0, 12, 24, 36, 48] + ([53, 58, 63][: max(0, int((end - 2880) // 300))]),
                            labelExpr="datum.value == 0 ? 'Tip-off' : datum.value <= 48 ? "
                                      "'End Q' + (datum.value / 12) : 'End OT'", grid=True))
    y = alt.Y("wp:Q", scale=alt.Scale(domain=[0, 1]), title=f"{side} win chance",
              axis=alt.Axis(format="%", values=[0, .25, .5, .75, 1]))
    base = alt.Chart(played).encode(x=x)
    area_hi = base.mark_area(interpolate="step-after", color=ui.BLUE, opacity=.16).encode(
        y=alt.Y("hi:Q", scale=alt.Scale(domain=[0, 1])), y2=alt.datum(.5))
    area_lo = base.mark_area(interpolate="step-after", color=ui.ORANGE, opacity=.16).encode(
        y=alt.Y("lo:Q", scale=alt.Scale(domain=[0, 1])), y2=alt.datum(.5))
    half = alt.Chart(pd.DataFrame({"y": [.5]})).mark_rule(color=ui.MUTED, strokeDash=[4, 4]).encode(y="y:Q")
    line = base.mark_line(interpolate="step-after", color=ui.NAVY, strokeWidth=2.4).encode(
        y=y, tooltip=[alt.Tooltip("score:N", title="Score (away-home)"),
                      alt.Tooltip("wp:Q", title=f"{side} win chance", format=".0%")])
    layers = [area_hi, area_lo, half, line]
    shown = calls[calls.elapsed <= t].copy()
    if not shown.empty:
        wp = np.array([wp_at(tl, e).wp_home for e in shown.elapsed])
        shown["wp"] = 1 - wp if flip else wp
        shown["min"] = shown.elapsed / 60
        shown["clock"] = [period_clock(a, b) for a, b in zip(shown.period, shown.remaining_seconds)]
        shown["what"] = shown.verdict.map(VERDICT_LABEL)
        shown["call"] = shown.team + ": " + shown.player_in + " in for " + shown.player_out
        shown["pick"] = shown.our_pick.fillna("")
        shown["gain"] = shown.wp_diff.fillna(0)
        dom = [MATCH, OURS, NO_EDGE, NO_READ]
        layers.append(alt.Chart(shown).mark_point(filled=True, size=150, stroke="white", strokeWidth=2,
                                                  opacity=1).encode(
            x="min:Q", y="wp:Q",
            color=alt.Color("what:N", scale=alt.Scale(domain=dom, range=[VERDICT_COLOR[d] for d in dom]),
                            legend=None),
            shape=alt.Shape("what:N", scale=alt.Scale(domain=dom, range=[VERDICT_SHAPE[d] for d in dom]),
                            legend=None),
            size=alt.condition(alt.datum.what == OURS, alt.value(260), alt.value(120)),
            tooltip=[alt.Tooltip("clock:N", title="Clock"), alt.Tooltip("call:N", title="Coach"),
                     alt.Tooltip("what:N", title="Verdict"), alt.Tooltip("pick:N", title="Our pick"),
                     alt.Tooltip("gain:Q", title="Win chance difference", format="+.1%")]))
    now = pd.DataFrame({"min": [t / 60], "wp": [float(played.wp.iloc[-1])]})
    layers.append(alt.Chart(now).mark_rule(color=ui.GOLD, strokeWidth=3).encode(x="min:Q"))
    layers.append(alt.Chart(now).mark_point(filled=True, size=320, color=ui.GOLD, stroke=ui.NAVY,
                                            strokeWidth=2.5, opacity=1).encode(x="min:Q", y="wp:Q"))
    return ui.altair_theme(alt.layer(*layers).properties(height=380))


def call_card(c, live):
    what = VERDICT_LABEL[c.verdict]
    color = VERDICT_COLOR[what]
    why = REASON.get(c.reason, "")
    margin = "tied" if c.margin == 0 else f"{'up' if c.margin > 0 else 'down'} {abs(c.margin)}"
    top = (f'<div class="top"><span><span class="tmchip">{c.team}</span>{period_clock(c.period, c.remaining_seconds)} · {margin}'
           f'{" · " + why if why else ""}</span></div>')
    who = f'<div class="who">{escape(c.player_in)} in for {escape(c.player_out)}</div>'
    if c.verdict == "ours":
        alt_ = (f'<div class="alt">Our pick: <b>{escape(c.our_pick)}</b> '
                f'<span class="gain">{c.wp_diff * 100:+.1f} pts win chance</span><br>'
                f'<span class="small">{c.pick_lift:+.1f} vs {c.coach_lift:+.1f} points per quarter in spots like this, '
                f'rest of the season</span></div>')
    elif c.verdict == "match":
        alt_ = f'<div class="alt">✓ Same call as our tool ({c.coach_lift:+.1f} pts per quarter in spots like this)</div>'
    elif c.verdict == "no_read":
        alt_ = f'<div class="alt">{escape(c.player_in)} has too few minutes in spots like this to judge.</div>'
    else:
        alt_ = '<div class="alt">No one on the bench had a clear edge here.</div>'
    return f'<div class="call{" now" if live else ""}" style="--c:{color}">{top}{who}{alt_}</div>'


def render(team, teams):
    st.markdown(CSS, unsafe_allow_html=True)
    st.markdown('<div class="section-tag">Replay a real game</div>', unsafe_allow_html=True)
    st.markdown("## What if our tool had been on the bench?")
    st.markdown("Pick one of the season's 40 tightest finishes. Press **Play** and watch the win chance move. "
                "Every time a coach sent in a substitute, we show who our tool would have sent in instead, "
                "and how much win chance that was worth.")
    games, timeline, subs = load()
    if games is None:
        st.info("Replay data is missing. Run `python -m src.game_replay` first.")
        return
    mine = games[(games.home_team == team) | (games.away_team == team)] if team else games.iloc[:0]
    order = pd.concat([mine, games[~games.game_id.isin(mine.game_id)]])
    labels = dict(zip(order.game_id, [game_label(g) for g in order.itertuples()]))

    def reset():
        st.session_state.rp_i = 10 ** 6  # clamp to the end below: show the whole game first
        st.session_state.rp_play = False

    c = st.columns([3, 1.3])
    gid = c[0].selectbox("Game", list(labels), format_func=labels.get, key="rp_game", on_change=reset,
                         help="The season's closest, most back-and-forth finishes (final margin 5 or less). "
                              "Your team's games come first.")
    g = games.set_index("game_id").loc[gid]
    g = g.assign(game_id=gid) if isinstance(g, pd.DataFrame) else pd.Series({**g.to_dict(), "game_id": gid})
    sides = [g.away_team, g.home_team]
    side = c[1].segmented_control("Win chance for", sides, default=team if team in sides else g.home_team,
                                  key=f"rp_side_{gid}") or g.home_team
    tl = timeline[timeline.game_id == gid].sort_values("elapsed", kind="stable").reset_index(drop=True)
    calls = subs[subs.game_id == gid].sort_values("elapsed", kind="stable")
    end = int(tl.elapsed.max())
    points = sorted(set(tl.elapsed) | set(calls.elapsed) | {0, end})
    st.session_state.setdefault("rp_i", len(points) - 1)
    st.session_state.setdefault("rp_play", False)
    st.session_state.rp_i = min(int(st.session_state.rp_i), len(points) - 1)

    big = calls[calls.verdict == "ours"].sort_values("wp_diff", ascending=False)
    b = st.columns([1, 1, 1.4, 1, 3])
    playing = st.session_state.rp_play
    if b[0].button("⏸ Pause" if playing else "▶ Play", type="primary", width="stretch", key="rp_btn"):
        st.session_state.rp_play = not playing
        if not playing and st.session_state.rp_i >= len(points) - 1:
            st.session_state.rp_i = 0
        st.rerun()
    if b[1].button("⏮ Tip-off", width="stretch", key="rp_start"):
        st.session_state.rp_i, st.session_state.rp_play = 0, False
    if b[2].button("⚡ Biggest missed call", width="stretch", disabled=big.empty, key="rp_big",
                   help="Jump to the check-in where our pick would have added the most win chance."):
        st.session_state.rp_i = points.index(int(big.iloc[0].elapsed))
        st.session_state.rp_play = False
    if b[3].button("Final ⏭", width="stretch", key="rp_end"):
        st.session_state.rp_i, st.session_state.rp_play = len(points) - 1, False
    only = b[4].toggle("Show only calls where we differ", key="rp_only")

    @st.fragment(run_every=TICK_SECONDS if st.session_state.rp_play else None)
    def stage():
        if st.session_state.rp_play:
            st.session_state.rp_i = min(st.session_state.rp_i + TICK_STEP, len(points) - 1)
            if st.session_state.rp_i >= len(points) - 1:
                st.session_state.rp_play = False
                st.rerun()
        i = st.select_slider("Game clock", options=list(range(len(points))), key="rp_i",
                             format_func=lambda k: clock(points[k]), label_visibility="collapsed")
        t = points[i]
        final = i == len(points) - 1
        row = wp_at(tl, t)
        st.markdown(scoreboard(g, row, t, teams, final), unsafe_allow_html=True)
        left, right = st.columns([1.75, 1], gap="large")
        with left:
            st.markdown(
                f'<div class="legend"><span style="--c:{ui.BLUE};--r:50%">{MATCH}</span>'
                f'<span style="--c:{ui.ORANGE};--r:2px;--t:rotate(45deg)">{OURS} (bigger = more win chance)</span>'
                f'<span style="--c:{ui.GRAY};--r:50%">No clear edge / not enough history</span>'
                f'<span style="--c:{ui.GOLD};--r:2px">Now</span></div>', unsafe_allow_html=True)
            st.altair_chart(chart(tl, calls, t, end, side, g), width="stretch")
        with right:
            sofar = calls[calls.elapsed <= t]
            feed = sofar[sofar.verdict == "ours"] if only else sofar
            st.markdown(f"**Bench calls so far** · {len(sofar)} check-ins")
            if feed.empty:
                st.caption("No bench calls yet. Press Play or drag the clock.")
            else:
                last = feed.iloc[-5:][::-1]
                st.markdown('<div class="feed">' + "".join(
                    call_card(x, live=(x.elapsed == t)) for x in last.itertuples()) + "</div>",
                    unsafe_allow_html=True)
                if len(feed) > 5:
                    st.caption(f"{len(feed) - 5} earlier calls are hidden. Drag the clock back to see them.")
        tiles = []
        for tm in sides:
            s = sofar[sofar.team == tm]
            judged = s[s.verdict.isin(["match", "ours"])]
            gain = s.wp_diff.fillna(0).sum()
            tiles.append((f"{(judged.verdict == 'match').sum()} of {len(judged)}",
                          f"{tm} calls that matched our pick",
                          f"{len(s)} bench check-ins so far; {len(s) - len(judged)} with no clear best option",
                          ui.BLUE))
            tiles.append((f"{gain * 100:+.1f} pts", f"{tm} win chance our picks would have added",
                          "Sum over the calls we'd change, one typical 4-minute stint each", ui.ORANGE))
        ui.kpis(tiles)

    stage()
    with st.expander("How the replay works, and what it does not claim"):
        st.markdown(
            "- **Games**: the 40 closest finishes of the 2025-26 season (final margin 5 or less), "
            "ranked by how much the win chance swung in the 4th quarter, how often the lead changed, and overtime.\n"
            "- **Win chance** comes from our score-and-clock model fit on all 2025-26 games (it only knows the score "
            "and time left, not who is playing; its accuracy was checked on games it did not see).\n"
            "- **Bench calls**: every time a reserve checked in, except when the game was already decided. "
            "Starters returning from rest are not counted.\n"
            "- **Our pick** uses the same measure as the *During the game* card, but built **without this game**: "
            "how the team did with each reserve in this kind of moment (time, score, the other team's lineup), "
            "compared with similar moments without them, over the rest of the season. Only reserves who were "
            "on the bench at that moment count as options. Differences under half a point per quarter count as a tie.\n"
            "- **Win chance difference** is a model estimate: the points-per-quarter gap over one typical "
            "4.3-minute stint, turned into win chance at that score and time. It shows the size of the "
            "decision, not proof that a different player would have changed the result.")
