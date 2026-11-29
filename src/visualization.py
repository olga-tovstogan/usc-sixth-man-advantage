"""One decision visualization for contextual bench comparisons."""

import altair as alt
import pandas as pd


MEASURES = {
    "lift": ("lift", "lower", "upper", "Context-matched bench lift · points per 12 minutes"),
    "leverage_lift": ("leverage_lift", "leverage_lower", "leverage_upper",
                      "Stakes-weighted bench lift · points per 12 average-leverage minutes"),
}


def bench_comparison(summary: pd.DataFrame, measure: str = "lift") -> alt.Chart:
    """Plot observed lift (plain or stakes-weighted) and descriptive game-bootstrap intervals."""
    value, low, high, title = MEASURES[measure]
    display = summary.loc[summary["eligible"]].sort_values(value, ascending=False).copy()
    display["shown"], display["shown_lower"], display["shown_upper"] = display[value], display[low], display[high]
    display["coverage_pct"] = display["coverage"] * 100
    display["direction"] = display["shown"].ge(0).map({True: "Above benchmark", False: "Below benchmark"})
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
        x=alt.X("shown_lower:Q", title=title, scale=alt.Scale(zero=True)),
        x2="shown_upper:Q",
    )
    points = base.mark_point(filled=True, size=115, stroke="white", strokeWidth=1.3).encode(
        x="shown:Q",
        tooltip=[
            alt.Tooltip("player:N", title="Reserve"),
            alt.Tooltip("lift:Q", title="Displayed lift / 12 min", format="+.2f"),
            alt.Tooltip("raw_lift:Q", title="Unshrunk lift / 12 min", format="+.2f"),
            alt.Tooltip("leverage_lift:Q", title="Stakes-weighted lift / 12 min", format="+.2f"),
            alt.Tooltip("shown_lower:Q", title="90% interval: lower", format="+.2f"),
            alt.Tooltip("shown_upper:Q", title="90% interval: upper", format="+.2f"),
            alt.Tooltip("avg_leverage:Q", title="Avg. stakes of his minutes (1 = typical)", format=".2f"),
            alt.Tooltip("matched_minutes:Q", title="Matched minutes", format=".1f"),
            alt.Tooltip("games:Q", title="Matched games", format=".0f"),
            alt.Tooltip("coverage_pct:Q", title="Exposure matched (%)", format=".1f"),
        ],
    )
    zero = alt.Chart(pd.DataFrame({"zero": [0]})).mark_rule(color="#706C67", strokeDash=[4, 4]).encode(x="zero:Q")
    return (zero + interval + points).properties(height=max(240, 35 * len(display))).configure_view(
        stroke=None
    ).configure_axis(gridColor="#EAE5DC", domain=False, labelColor="#504A43", titleColor="#504A43")
