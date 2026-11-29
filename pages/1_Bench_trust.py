"""Hero view: does each reserve's high-leverage trust match his impact?

Reads only deploy/<season>/navya (built by `python -m src.export_navya`).
Impact = leverage-weighted, opponent-adjusted context lift per 12 minutes,
recomputed for the active filters. Trust = share of the reserve's bench
minutes at leverage >= 1.5.
"""

from pathlib import Path

import altair as alt
import numpy as np
import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parents[1] / "deploy" / "2025-2026" / "navya"
PRIOR, MIN_MIN, MIN_GAMES = 480.0, 30.0, 5
BLUE, ORANGE, GRAY = "#257de0", "#f47230", "#b3b3b3"
QUAD_COLORS = {"Underused": BLUE, "Overtrusted": ORANGE, "Trusted and delivering": GRAY,
               "Low-leverage role fits": GRAY}

st.set_page_config(page_title="Bench trust vs impact", layout="wide")


@st.cache_data
def load():
    ex = pd.read_csv(ROOT / "exposures.csv.gz")
    shots = pd.read_parquet(ROOT / "shots.parquet")
    bands = pd.read_csv(ROOT / "bands.csv")
    roles = pd.read_csv(ROOT / "roles.csv")
    return ex, shots, bands, roles


def summarize(ex):
    ex = ex.assign(hl_min=ex.minutes.where(ex.hl, 0.0))
    g = ex.groupby(["team", "player"]).agg(minutes=("minutes", "sum"), lm=("lm", "sum"), le=("le", "sum"),
                                          hl_min=("hl_min", "sum"), games=("game_id", "nunique")).reset_index()
    g["impact"] = 12 * g["le"] / (g["lm"] + PRIOR)
    g["trust"] = g.hl_min / g.minutes
    g = g[(g.minutes >= MIN_MIN) & (g.games >= MIN_GAMES)].copy()
    cut = g.trust.median()
    good, trusted = g.impact > 0, g.trust >= cut
    g["quadrant"] = np.select([good & trusted, good & ~trusted, ~good & trusted],
                              ["Trusted and delivering", "Underused", "Overtrusted"], "Low-leverage role fits")
    return g, cut


ex, shots, bands, roles = load()
st.title("Is each reserve trusted with the minutes he earns?")
st.caption("2025-26 play-by-play only. Impact: points of margin per 12 bench minutes above the same team's "
           "lineups in the same score, clock and opponent-starter situation, adjusted for opponent strength and "
           "weighted by win-probability leverage, shrunk toward 0 (480-minute prior). Trust: share of a reserve's "
           "bench minutes in the top 12.5% highest-leverage moments. Observational, not causal.")

c = st.columns(5)
team = c[0].selectbox("Team", ["All teams"] + sorted(ex.team.unique()))
comp = c[1].selectbox("Games", ["All games", "Regular Season", "Playoffs"])
unit = c[2].selectbox("Unit on floor", ["Any unit", "Staggered with starters", "All-bench"])
b2b = c[3].selectbox("Rest", ["All games", "Back-to-backs only", "Rested only"])
reason = c[4].selectbox("Entry reason", ["Any entry"] + sorted(ex.entry_reason.unique()))

primary = st.toggle("Primary reserves only (came off the bench in at least half his games)", value=True)
f = ex
if primary:
    keep = roles[roles.bench_game_share >= 0.5][["team", "player"]]
    f = f.merge(keep, on=["team", "player"])
if team != "All teams":
    f = f[f.team == team]
if comp != "All games":
    f = f[f.competition == comp]
if unit == "All-bench":
    f = f[f.unit == "All-bench"]
elif unit == "Staggered with starters":
    f = f[f.unit != "All-bench"]
if b2b != "All games":
    f = f[f.b2b == (b2b == "Back-to-backs only")]
if reason != "Any entry":
    f = f[f.entry_reason == reason]

g, cut = summarize(f)
if g.empty:
    st.info("No reserve has 30 matched minutes in 5 games under these filters.")
    st.stop()

k = st.columns(4)
k[0].metric("Reserves shown", len(g))
k[1].metric("Underused", int((g.quadrant == "Underused").sum()))
k[2].metric("Overtrusted", int((g.quadrant == "Overtrusted").sum()))
k[3].metric("Trust vs impact correlation", f"{g.impact.corr(g.trust):.2f}")

g["label"] = g.player + " (" + g.team + ")"
show_labels = pd.concat([g[g.quadrant == "Underused"].nlargest(2, "impact"),
                         g[g.quadrant == "Overtrusted"].nsmallest(3, "impact")])
base = alt.Chart(g)
points = base.mark_circle(size=90, opacity=0.85, stroke="white", strokeWidth=1).encode(
    x=alt.X("trust:Q", title="Trust: share of bench minutes in high-leverage moments", axis=alt.Axis(format="%")),
    y=alt.Y("impact:Q", title="Impact: leverage-weighted lift per 12 min"),
    color=alt.Color("quadrant:N", scale=alt.Scale(domain=list(QUAD_COLORS), range=list(QUAD_COLORS.values())),
                    legend=alt.Legend(orient="top", title=None)),
    tooltip=[alt.Tooltip("label:N", title="Reserve"), alt.Tooltip("impact:Q", format="+.2f"),
             alt.Tooltip("trust:Q", format=".1%"), alt.Tooltip("minutes:Q", format=",.0f", title="Bench min"),
             alt.Tooltip("games:Q"), alt.Tooltip("quadrant:N")])
rules = alt.Chart(pd.DataFrame({"y": [0]})).mark_rule(color="#666666", strokeDash=[4, 4]).encode(y="y:Q") + \
    alt.Chart(pd.DataFrame({"x": [cut]})).mark_rule(color="#666666", strokeDash=[4, 4]).encode(x="x:Q")
labels = alt.Chart(show_labels).mark_text(align="left", dx=7, fontSize=11, color="#191919").encode(
    x="trust:Q", y="impact:Q", text="label:N")
st.altair_chart((rules + points + labels).properties(height=520), use_container_width=True)
st.caption("Top-left = underused (helps, rarely trusted late and close). Bottom-right = overtrusted. "
           "Lines: zero impact and median trust. Half-season repeatability of impact is r = 0.33; "
           "single-season clutch splits are noise (r = 0.03), so judge reserves on this one number.")

st.subheader("Drill-down: shots by his lineups")
pick = st.selectbox("Reserve", g.sort_values("impact", ascending=False).label)
row = g[g.label == pick].iloc[0]
hl_only = st.toggle("High-leverage moments only", value=False)
s = shots[(shots.reserve == row.player) & (shots.team == row.team)]
if hl_only:
    s = s[s.leverage >= 1.5]
b = bands[(bands.player == row.player) & (bands.team == row.team)]
m = st.columns(4)
m[0].metric("Impact (filtered)", f"{row.impact:+.2f}")
if not b.empty:
    m[1].metric("Full-season vs replaced player", f"{b.rep_lev_lift.iloc[0]:+.2f}",
                help=f"90% band {b.rep_lower.iloc[0]:+.2f} to {b.rep_upper.iloc[0]:+.2f}; repeats poorly, context only")
m[2].metric("Team shots with him on", f"{len(s):,}")
m[3].metric("FG%", f"{s.made.mean():.1%}" if len(s) else "n/a")
court = alt.Chart(s).mark_circle(size=28, opacity=0.6).encode(
    x=alt.X("y_ft:Q", scale=alt.Scale(domain=[0, 50]), title=None, axis=None),
    y=alt.Y("x_ft:Q", scale=alt.Scale(domain=[0, 47]), title=None, axis=None),
    color=alt.Color("made:N", scale=alt.Scale(domain=[True, False], range=[BLUE, ORANGE]),
                    legend=alt.Legend(orient="top", title=None, labelExpr="datum.value ? 'Made' : 'Missed'")),
    tooltip=["area_detail", "type", alt.Tooltip("leverage:Q", format=".2f")])
rim = alt.Chart(pd.DataFrame({"x": [25], "y": [5.25]})).mark_point(shape="circle", size=300, color="#191919",
                                                                    filled=False).encode(x="x:Q", y="y:Q")
st.altair_chart((court + rim).properties(height=440, width=470), use_container_width=False)
zones = s.groupby("area_detail").made.agg(["size", "mean"]).rename(columns={"size": "shots", "mean": "FG%"})
st.dataframe(zones.sort_values("shots", ascending=False).style.format({"FG%": "{:.1%}"}))
with st.expander("Table view"):
    st.dataframe(g.drop(columns=["lm", "le", "label"]).sort_values("impact", ascending=False), hide_index=True)
