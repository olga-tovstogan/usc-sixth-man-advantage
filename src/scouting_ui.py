"""Pregame card, 'From past games': earlier games against the next opponent, the bench calls we'd
change, and a few notes that repeat across those games. Reads deploy/<season>/scouting
(built by `python -m src.scouting`)."""

from collections import Counter
from pathlib import Path

import pandas as pd
import streamlit as st

from src.replay_ui import period_clock, step_view

ROOT = Path(__file__).resolve().parents[1] / "deploy" / "2025-2026" / "scouting"
MIN_MEETINGS, FALLBACK_GAMES, TOP_CALLS, MAX_NOTES = 2, 5, 3, 3


@st.cache_data
def load():
    if not (ROOT / "games.csv").exists():
        return None, None, None
    games = pd.read_csv(ROOT / "games.csv", dtype={"game_id": str})
    subs = pd.read_csv(ROOT / "subs.csv.gz", dtype={"game_id": str})
    timeline = pd.read_csv(ROOT / "timeline.csv.gz", dtype={"game_id": str})
    return games, subs, timeline


def past_games(games, team, opp):
    """Games against `opp`, newest first; the team's last 5 games if they met fewer than twice."""
    mine = games[(games.home_team == team) | (games.away_team == team)].sort_values("date", ascending=False)
    met = mine[(mine.home_team == opp) | (mine.away_team == opp)]
    return (met, True) if len(met) >= MIN_MEETINGS else (mine.head(FALLBACK_GAMES), False)


def call_line(c):
    margin = "tied" if c.margin == 0 else f"{'up' if c.margin > 0 else 'down'} {abs(c.margin)}"
    worth = f" (+{c.wp_diff * 100:.1f} pts win chance)" if c.wp_diff >= 0.0005 else ""
    why = (f"{c.player_in} is on the season's rethink list for close games." if c.coach_rethink else
           f"Your team was {round(c.pick_lift, 1) + 0.0:+.1f} vs {round(c.coach_lift, 1) + 0.0:+.1f} points per quarter with them in spots like "
           f"this.")
    return (f"- **{period_clock(c.period, c.remaining_seconds)}, {margin}** · You sent in {c.player_in} for "
            f"{c.player_out} · We'd send **{c.our_pick}**{worth}  \n  {why}")


def notes(calls):
    """Up to three notes from patterns that happen at least twice across the games shown."""
    out, used = [], set()
    pairs = Counter(zip(calls.player_in, calls.our_pick))
    for (coach, pick), n in pairs.most_common():
        if n >= 2 and not {coach, pick} & used:
            out.append(f"**{n} times** you went to {coach} when we'd have sent {pick}.")
            used |= {coach, pick}
    for pick, n in Counter(calls.our_pick).most_common():
        if n >= 2 and pick not in used:
            out.append(f"Look to **{pick}** sooner: we'd have sent them in {n} times in these games.")
            used.add(pick)
    for coach, n in Counter(calls.player_in).most_common():
        if n >= 2 and coach not in used:
            out.append(f"Think twice about **{coach}** when it's close: we'd have sent someone else {n} times.")
            used.add(coach)
    return out[:MAX_NOTES]


def render(team, teams):
    st.markdown("### From past games")
    games, subs, timeline = load()
    if games is None:
        st.info("Scouting data is missing. Run `python -m src.scouting` first.")
        return
    opps = sorted({*games.home_team, *games.away_team} - {team})
    opp = st.selectbox("Next opponent", opps, key="sc_opp", format_func=lambda t: f"{teams.get(t, t)} ({t})")
    shown, met = past_games(games, team, opp)
    if not met:
        n = len(games[((games.home_team == team) & (games.away_team == opp)) |
                      ((games.away_team == team) & (games.home_team == opp))])
        st.caption(f"You played {opp} {'once' if n == 1 else 'no times'} this season, so here are your last "
                   f"{len(shown)} games.")
    calls = subs[subs.game_id.isin(shown.game_id) & (subs.team == team) & (subs.verdict == "ours")]

    tips = notes(calls)
    with st.container(border=True):
        st.markdown("**Keep in mind for the next game**")
        st.markdown("\n".join(f"- {t}" for t in tips) if tips else "No pattern repeats across these games yet.")

    def label(g):
        home = g.home_team == team
        us, them = (g.home_score, g.away_score) if home else (g.away_score, g.home_score)
        n = int((calls.game_id == g.game_id).sum())
        return (f"{pd.Timestamp(g.date).strftime('%b %-d')} · {'vs' if home else 'at'} "
                f"{g.away_team if home else g.home_team} · {'Won' if us > them else 'Lost'} {us}–{them} · "
                f"{n} call{'s' if n != 1 else ''} we'd change")

    labels = {g.game_id: label(g) for g in shown.itertuples()}
    gid = st.selectbox("Past game", list(labels), format_func=labels.get, key=f"sc_game_{team}_{opp}")
    g = shown.set_index("game_id").loc[gid]
    top = calls[calls.game_id == gid].sort_values("wp_diff", ascending=False).head(TOP_CALLS)
    st.markdown("**The calls we'd most change**")
    st.markdown("\n".join(call_line(c) for c in top.itertuples()) if len(top)
                else "No bench calls we'd change in this game.")
    st.markdown("**Step through every bench call**")
    tl = timeline[timeline.game_id == gid].sort_values("elapsed", kind="stable").reset_index(drop=True)
    mine = subs[(subs.game_id == gid) & (subs.team == team)].sort_values("elapsed", kind="stable")
    step_view(tl, mine, team, g, f"sc_{gid}_{team}", "sc")
