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
VERDICT_COLOR = {MATCH: ui.BLUE, OURS: ui.ORANGE, NO_EDGE: ui.GRAY, NO_READ: "#3a4458"}
VERDICT_SHAPE = {MATCH: "circle", OURS: "diamond", NO_EDGE: "circle", NO_READ: "circle"}
REASON = {"rest": "rest a starter", "quarter_start": "start of the quarter", "timeout": "out of a timeout",
          "opponent_run": "during the other team's run", "foul_trouble": "starter in foul trouble"}
TICK_SECONDS, TICK_STEP = 0.45, 2

CSS = f"""
<style>
.sb {{display:grid;grid-template-columns:1fr auto 1fr;align-items:end;gap:1rem;padding:1.3rem 1.6rem 1.1rem;
  border-radius:18px;color:#fff;margin-top:.4rem;border:1px solid {ui.LINE};
  background:radial-gradient(600px 200px at 50% -40%, rgba(242,193,78,.22), transparent 70%),
             linear-gradient(135deg,#22304d 0%,#1a2540 60%,#1f1d33 100%);box-shadow:0 14px 30px rgba(0,0,0,.28);}}
.sb .tm {{display:flex;flex-direction:column;}}
.sb .tm.r {{align-items:flex-end;text-align:right;}}
.sb .ab {{font:700 .74rem/1 Inter,sans-serif;letter-spacing:.16em;color:#94a3b8;}}
.sb .nm {{font:600 1.05rem/1.2 Inter,sans-serif;margin-top:.35rem;color:#e2e8f0;}}
.sb .pts {{font:700 3.4rem/1 Inter,sans-serif;font-variant-numeric:tabular-nums;margin-top:.35rem;letter-spacing:-.02em;}}
.sb .mid {{text-align:center;padding-bottom:.35rem;}}
.sb .clk {{font:800 1.8rem/1 Inter,sans-serif;font-variant-numeric:tabular-nums;color:{ui.GOLD};}}
.sb .lbl {{font:600 .72rem/1 Inter,sans-serif;letter-spacing:.14em;color:#94a3b8;margin-top:.45rem;text-transform:uppercase;}}
.wpbar {{grid-column:1 / -1;display:flex;height:8px;border-radius:99px;overflow:hidden;background:#ffffff1a;margin-top:.5rem;}}
.wpbar div {{transition:width .35s ease;}}
.wpl {{grid-column:1 / -1;display:flex;justify-content:space-between;font:600 .88rem Inter,sans-serif;
  margin-top:-.45rem;color:#cbd5e1;font-variant-numeric:tabular-nums;}}
.wpl b {{color:#fff;}}
.feedhead {{font:700 .78rem/1 Inter,sans-serif;letter-spacing:.14em;text-transform:uppercase;color:{ui.MUTED};
  margin:.2rem 0 .7rem;}}
.feed {{display:flex;flex-direction:column;gap:.5rem;}}
.call {{border:1px solid {ui.LINE};border-left:4px solid var(--c);border-radius:12px;padding:.7rem .9rem;
  background:linear-gradient(180deg, rgba(255,255,255,.06), rgba(255,255,255,.025));}}
.call .top {{font:600 .76rem Inter,sans-serif;color:{ui.MUTED};letter-spacing:.02em;}}
.call .who {{font:600 1rem/1.35 Inter,sans-serif;color:{ui.INK};margin-top:.25rem;}}
.call .alt {{font:500 .92rem/1.4 Inter,sans-serif;color:{ui.INK2};margin-top:.15rem;}}
.call .small {{font:500 .8rem Inter,sans-serif;color:{ui.MUTED};}}
.call .gain {{font:700 .92rem Inter,sans-serif;color:{ui.ORANGE};margin-left:.35rem;}}
.call.now {{box-shadow:0 0 0 2px {ui.GOLD}aa;}}
.tmchip {{display:inline-block;font:700 .7rem Inter,sans-serif;letter-spacing:.06em;color:{ui.NAVY};
  background:{ui.INK2};border:none;border-radius:5px;padding:.05rem .35rem;margin-right:.4rem;}}
.qcard {{border:1px solid {ui.LINE};border-radius:10px;padding:.5rem .6rem;margin-top:-.4rem;
  background:rgba(255,255,255,.03);font:500 .84rem/1.4 Inter,sans-serif;color:{ui.INK2};min-height:4.6rem;}}
.qcard.muted {{color:{ui.MUTED};display:flex;align-items:center;justify-content:center;}}
.qcard .qs {{font:700 .95rem Inter,sans-serif;color:{ui.INK};}}
.qcard .qs span {{font-weight:500;color:{ui.MUTED};font-size:.78rem;}}
.qcard .qw.up, .lastint .up {{color:{ui.BLUE};}}
.qcard .qw.down, .lastint .down {{color:{ui.ORANGE};}}
.qcard .o {{color:{ui.ORANGE};}}
.lastint {{margin:.7rem 0 .2rem;padding:.65rem 1rem;border-radius:12px;border:1px solid {ui.LINE};
  background:rgba(255,255,255,.04);font:500 .98rem/1.5 Inter,sans-serif;color:{ui.INK2};}}
.lastint b {{color:{ui.INK};}}
.legend {{display:flex;flex-wrap:wrap;gap:1.1rem;font:500 .86rem Inter,sans-serif;color:{ui.INK2};margin:.9rem 0 .2rem;}}
.legend span::before {{content:"";display:inline-block;width:10px;height:10px;margin-right:.4rem;
  background:var(--c);border-radius:var(--r);vertical-align:0;transform:var(--t);}}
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


STEP = 180  # seconds: the replay steps through the game 3 minutes at a time


def periods(end):
    """(name, start, stop) in elapsed seconds for every period the game reached."""
    out = [(f"Q{q}", (q - 1) * 720, q * 720) for q in range(1, 5)]
    k = 1
    while 2880 + (k - 1) * 300 < end:
        out.append(("OT" if k == 1 else f"OT{k}", 2880 + (k - 1) * 300, 2880 + k * 300))
        k += 1
    return out


def step_index(points, i, seconds):
    """Index of the point closest to points[i] + seconds, always moving at least one step if possible."""
    target = points[i] + seconds
    j = int(np.argmin([abs(x - target) for x in points]))
    if j == i:
        j = min(i + 1, len(points) - 1) if seconds > 0 else max(i - 1, 0)
    return j


def interval_summary(tl, calls, start, stop, side, g):
    """Score, win-chance change and bench calls between two elapsed times, from `side`'s point of view."""
    a, b = wp_at(tl, start), wp_at(tl, stop)
    home = side == g.home_team
    own = lambda r: int(r.home_score if home else r.away_score)  # noqa: E731
    opp = lambda r: int(r.away_score if home else r.home_score)  # noqa: E731
    wp = lambda r: float(r.wp_home if home else 1 - r.wp_home)  # noqa: E731
    c = calls[(calls.elapsed > start) & (calls.elapsed <= stop)] if start > 0 else calls[calls.elapsed <= stop]
    return {"own": own(b) - own(a), "opp": opp(b) - opp(a), "wp_start": wp(a), "wp_end": wp(b),
            "calls": len(c), "ours": int((c.verdict == "ours").sum()), "match": int((c.verdict == "match").sum()),
            "gain": float(c.wp_diff.fillna(0).sum())}


def scoreboard(g, row, t, teams, final):
    home_wp = float(row.wp_home)
    lbl = "Win chance at the buzzer" if final else "Win chance now"
    return (f'<div class="sb">'
            f'<div class="tm"><span class="ab">{g.away_team} · AWAY</span>'
            f'<span class="nm">{escape(teams.get(g.away_team, g.away_team))}</span>'
            f'<span class="pts">{int(row.away_score)}</span></div>'
            f'<div class="mid"><div class="clk">{"FINAL" if final else clock(t)}</div>'
            f'<div class="lbl">{escape(g.data_set.replace("NBA 2025-2026 ", ""))}</div></div>'
            f'<div class="tm r"><span class="ab">HOME · {g.home_team}</span>'
            f'<span class="nm">{escape(teams.get(g.home_team, g.home_team))}</span>'
            f'<span class="pts">{int(row.home_score)}</span></div>'
            f'<div class="wpbar"><div style="width:{(1 - home_wp) * 100:.1f}%;background:#94a3b8"></div>'
            f'<div style="width:{home_wp * 100:.1f}%;background:#fff"></div></div>'
            f'<div class="wpl"><span><b>{(1 - home_wp) * 100:.0f}%</b> {g.away_team}</span><span style="text-transform:uppercase;letter-spacing:.12em;font-size:.74rem">{lbl}</span>'
            f'<span>{g.home_team} <b>{home_wp * 100:.0f}%</b></span></div></div>')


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
    area_hi = base.mark_area(interpolate="step-after", color=ui.BLUE, opacity=.22).encode(
        y=alt.Y("hi:Q", scale=alt.Scale(domain=[0, 1])), y2=alt.datum(.5))
    area_lo = base.mark_area(interpolate="step-after", color=ui.ORANGE, opacity=.22).encode(
        y=alt.Y("lo:Q", scale=alt.Scale(domain=[0, 1])), y2=alt.datum(.5))
    half = alt.Chart(pd.DataFrame({"y": [.5]})).mark_rule(color=ui.MUTED, strokeDash=[4, 4]).encode(y="y:Q")
    line = base.mark_line(interpolate="step-after", color=ui.INK, strokeWidth=2).encode(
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
        layers.append(alt.Chart(shown).mark_point(filled=True, size=150, stroke=ui.NAVY, strokeWidth=2,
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
    layers.append(alt.Chart(now).mark_rule(color=ui.GOLD, strokeWidth=1.5, strokeDash=[3, 3]).encode(x="min:Q"))
    layers.append(alt.Chart(now).mark_point(filled=True, size=220, color=ui.GOLD, stroke=ui.NAVY,
                                            strokeWidth=3, opacity=1).encode(x="min:Q", y="wp:Q"))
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
        alt_ = f'<div class="alt">Same call as our tool ({c.coach_lift:+.1f} pts per quarter in spots like this)</div>'
    elif c.verdict == "no_read":
        alt_ = f'<div class="alt">{escape(c.player_in)} has too few minutes in spots like this to judge.</div>'
    else:
        alt_ = '<div class="alt">No one on the bench had a clear edge here.</div>'
    return f'<div class="call{" now" if live else ""}" style="--c:{color}">{top}{who}{alt_}</div>'


def render(team, teams):
    st.markdown(CSS, unsafe_allow_html=True)
    st.markdown('<div class="section-tag">For the front office · replay a real game</div>', unsafe_allow_html=True)
    st.markdown("## Replay a game: would our tool have made the same calls?")
    ui.howto(["Pick a game, press <b style='color:inherit'>Play</b>, or step 3 minutes at a time.",
              "The line is your team's chance of winning. Each dot is a substitution: "
              "<b style='color:#338ced'>blue</b> = same call as our tool, "
              "<b style='color:#e76624'>orange</b> = we'd have sent someone else.",
              "The cards on the right say who should have gone in, and what it was worth."])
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

    def go(i):
        st.session_state.rp_i, st.session_state.rp_play = i, False

    def toggle_play():
        if not st.session_state.rp_play and st.session_state.rp_i >= len(points) - 1:
            st.session_state.rp_i = 0
        st.session_state.rp_play = not st.session_state.rp_play

    b = st.columns([1.1, 1, 1, 1.5, 2.6], vertical_alignment="center")
    playing = st.session_state.rp_play
    b[0].button("Pause" if playing else "Play", type="primary", on_click=toggle_play,
                icon=":material/pause:" if playing else ":material/play_arrow:", width="stretch", key="rp_btn")
    b[1].button("3 min", icon=":material/fast_rewind:", width="stretch", key="rp_back",
                on_click=lambda: go(step_index(points, st.session_state.rp_i, -STEP)), help="Go back 3 minutes")
    b[2].button("3 min", icon=":material/fast_forward:", width="stretch", key="rp_fwd",
                on_click=lambda: go(step_index(points, st.session_state.rp_i, STEP)), help="Go forward 3 minutes")
    b[3].button("Biggest missed call", icon=":material/bolt:", width="stretch", disabled=big.empty, key="rp_big",
                on_click=lambda: go(points.index(int(big.iloc[0].elapsed))) if not big.empty else None,
                help="Jump to the substitution where our pick would have added the most win chance.")
    only = b[4].toggle("Only show calls where we differ", key="rp_only")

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
        opp_side = g.away_team if side == g.home_team else g.home_team
        # Quarter by quarter: jump to the end of any quarter; played quarters show their score, win-chance change, calls
        st.markdown('<div class="feedhead" style="margin-top:.4rem">Quarter by quarter · tap to jump to its end</div>',
                    unsafe_allow_html=True)
        per = periods(end)
        qc = st.columns(len(per))
        for col, (name, a, z) in zip(qc, per):
            stop = min(z, end)
            col.button(name, key=f"rp_q_{name}", width="stretch",
                       type="primary" if a < t <= stop or (t == 0 and a == 0) else "secondary",
                       on_click=lambda z=stop: go(int(np.searchsorted(points, z, side="right")) - 1))
            if t <= a:
                col.markdown('<div class="qcard muted">Not played yet</div>', unsafe_allow_html=True)
                continue
            q = interval_summary(tl, calls, a, min(stop, t), side, g)
            d = (q["wp_end"] - q["wp_start"]) * 100
            cls = "up" if d >= 0.5 else "down" if d <= -0.5 else ""
            calls_txt = f'{q["calls"]} call{"s" if q["calls"] != 1 else ""}' + \
                (f' · <b class="o">{q["ours"]} we\'d change</b>' if q["ours"] else "")
            col.markdown(f'<div class="qcard"><div class="qs">{side} {q["own"]}–{q["opp"]} {opp_side}'
                         f'{" <span>so far</span>" if t < stop else ""}</div>'
                         f'<div class="qw {cls}">{d:+.0f} pts win chance</div><div class="qn">{calls_txt}</div></div>',
                         unsafe_allow_html=True)
        st.markdown(scoreboard(g, row, t, teams, final), unsafe_allow_html=True)
        if t > 0:
            a = max(0, t - STEP)
            q = interval_summary(tl, calls, a, t, side, g)
            d = (q["wp_end"] - q["wp_start"]) * 100
            calls_txt = "no bench calls" if not q["calls"] else \
                f'{q["calls"]} bench call{"s" if q["calls"] != 1 else ""}' + \
                (f', {q["ours"]} we\'d change ({q["gain"] * 100:+.1f} pts)' if q["ours"] else "")
            st.markdown(f'<div class="lastint"><b>Last 3 minutes</b> ({clock(a)} → {clock(t)}): '
                        f'{side} {q["own"]}–{q["opp"]} {opp_side} · {side} win chance '
                        f'<b class="{"up" if d >= 0 else "down"}">{d:+.0f} pts</b> · {calls_txt}</div>',
                        unsafe_allow_html=True)
        left, right = st.columns([1.75, 1], gap="large")
        with left:
            st.markdown(
                f'<div class="legend"><span style="--c:{ui.BLUE};--r:50%">{MATCH}</span>'
                f'<span style="--c:{ui.ORANGE};--r:2px;--t:rotate(45deg)">{OURS} (bigger = more win chance)</span>'
                f'<span style="--c:{ui.GRAY};--r:50%">No clear edge / not enough history</span>'
                f'<span style="--c:{ui.GOLD};--r:50%">Now</span></div>', unsafe_allow_html=True)
            st.altair_chart(chart(tl, calls, t, end, side, g), width="stretch")
        with right:
            sofar = calls[calls.elapsed <= t]
            feed = sofar[sofar.verdict == "ours"] if only else sofar
            st.markdown(f'<div class="feedhead">Bench calls · {len(sofar)} so far</div>', unsafe_allow_html=True)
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
