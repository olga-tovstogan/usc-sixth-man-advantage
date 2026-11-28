"""One decision visualization for contextual bench comparisons."""

import altair as alt
import pandas as pd


def bench_comparison(summary: pd.DataFrame) -> alt.Chart:
    """Plot observed lift and descriptive game-bootstrap intervals."""
    display = summary.loc[summary["eligible"]].sort_values("lift", ascending=False).copy()
    display["coverage_pct"] = display["coverage"] * 100
    display["direction"] = display["lift"].ge(0).map({True: "Above benchmark", False: "Below benchmark"})
    order = display["player"].tolist()
    base = alt.Chart(display).encode(
        y=alt.Y("player:N", title=None, sort=order, axis=alt.Axis(labelFontSize=13, labelLimit=220)),
        color=alt.Color(
            "direction:N",
            scale=alt.Scale(domain=["Above benchmark", "Below benchmark"], range=["#A66F00", "#8A1633"]),
            legend=None,
        ),
    )
    interval = base.mark_rule(strokeWidth=2.5, opacity=0.55).encode(
        x=alt.X("lower:Q", title="Context-matched bench lift · points per 12 minutes", scale=alt.Scale(zero=True)),
        x2="upper:Q",
    )
    points = base.mark_point(filled=True, size=115, stroke="white", strokeWidth=1.3).encode(
        x="lift:Q",
        tooltip=[
            alt.Tooltip("player:N", title="Reserve"),
            alt.Tooltip("lift:Q", title="Displayed lift / 12 min", format="+.2f"),
            alt.Tooltip("raw_lift:Q", title="Unshrunk lift / 12 min", format="+.2f"),
            alt.Tooltip("lower:Q", title="90% interval: lower", format="+.2f"),
            alt.Tooltip("upper:Q", title="90% interval: upper", format="+.2f"),
            alt.Tooltip("matched_minutes:Q", title="Matched minutes", format=".1f"),
            alt.Tooltip("games:Q", title="Matched games", format=".0f"),
            alt.Tooltip("coverage_pct:Q", title="Exposure matched (%)", format=".1f"),
        ],
    )
    zero = alt.Chart(pd.DataFrame({"zero": [0]})).mark_rule(color="#706C67", strokeDash=[4, 4]).encode(x="zero:Q")
    return (zero + interval + points).properties(height=max(240, 35 * len(display))).configure_view(
        stroke=None
    ).configure_axis(gridColor="#EAE5DC", domain=False, labelColor="#504A43", titleColor="#504A43")
