"""Visual layer for the Bench Trust page: type, color, cards, hero and KPI tiles.

Presentation only: nothing here reads data or computes a metric.
"""

from html import escape

import streamlit as st

CARDINAL, GOLD, NAVY = "#8c1d24", "#f2c14e", "#0f172a"
BLUE, ORANGE, GRAY = "#2a78d6", "#eb6834", "#c3c2b7"
INK, INK2, MUTED, GRID = "#0f172a", "#334155", "#64748b", "#eef0f3"
LINE, SOFT = "#e2e5ea", "#f8f9fb"
FONT = '"Inter", system-ui, -apple-system, "Segoe UI", sans-serif'
SERIF = '"Source Serif 4", Georgia, "Times New Roman", serif'
HEAD = FONT

_CSS = f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&family=Source+Serif+4:opsz,wght@8..60,600;8..60,700&display=swap');
:root {{ --card:#fff; --line:{LINE}; --soft:{SOFT}; }}
html, body, .stApp, p, li, label, input, button, select, textarea,
[data-testid="stMarkdownContainer"] {{ font-family:{FONT}; }}
.stApp {{ background:#fff; color:{INK}; font-feature-settings:"tnum" 1, "cv11" 1; }}
header[data-testid="stHeader"] {{ background:transparent; height:0; }}
.stAppDeployButton, [data-testid="stToolbar"], [data-testid="stDecoration"] {{ display:none !important; }}
.block-container {{ max-width:1240px; padding-top:1.6rem; padding-bottom:4rem; }}
h1, h2, h3, h4 {{ font-family:{FONT} !important; letter-spacing:-.015em; color:{INK} !important; }}
h2 {{ font-family:{SERIF} !important; font-size:1.85rem !important; font-weight:700 !important; letter-spacing:-.01em;
  line-height:1.2 !important; padding-top:.2rem !important; }}
h3 {{ font-size:1.2rem !important; font-weight:700 !important; }}
h4 {{ font-size:1.02rem !important; font-weight:700 !important; }}
.stMarkdown p, .stMarkdown li {{ font-size:1.03rem; line-height:1.6; color:{INK2}; }}
.stMarkdown b, .stMarkdown strong {{ color:{INK}; font-weight:650; }}
.stCaption p, [data-testid="stCaptionContainer"] p {{ color:{MUTED} !important; font-size:.9rem !important; }}
@media (prefers-reduced-motion: reduce) {{ * {{ animation:none !important; transition:none !important; }} }}

/* Masthead */
.mast {{ border-bottom:1px solid var(--line); padding:0 0 22px; margin:0 0 6px; }}
.mast .eyebrow {{ font:700 .78rem/1 {FONT}; letter-spacing:.16em; text-transform:uppercase; color:{CARDINAL}; }}
.mast h1 {{ font-family:{SERIF} !important; font-size:3.1rem; line-height:1.04; font-weight:700; margin:.55rem 0 .6rem;
  padding:0; letter-spacing:-.02em; }}
.mast p {{ font-size:1.25rem; line-height:1.5; color:{INK2}; max-width:860px; margin:0; }}

/* Headline numbers: one band, hairline dividers */
.kpis {{ display:grid; grid-template-columns:repeat(var(--n, 3), 1fr); border:1px solid var(--line); border-radius:14px;
  background:#fff; margin:14px 0 22px; overflow:hidden; }}
@media (max-width:900px) {{ .kpis {{ grid-template-columns:1fr; }} }}
.kpi {{ padding:20px 24px 18px; border-left:1px solid var(--line); position:relative; }}
.kpi:first-child {{ border-left:none; }}
.kpi::before {{ content:""; position:absolute; left:24px; top:0; width:36px; height:3px; background:var(--c); }}
.kpi .num {{ font:700 2.35rem/1.05 {FONT}; color:{INK}; letter-spacing:-.02em; }}
.kpi .lbl {{ font-size:.98rem; color:{INK}; margin-top:8px; line-height:1.4; font-weight:600; }}
.kpi .sub {{ font-size:.86rem; color:{MUTED}; margin-top:5px; line-height:1.45; }}

/* Cards */
.answer {{ background:#fff; border-radius:14px; padding:22px 26px; border:1px solid var(--line);
  border-left:4px solid var(--c, {BLUE}); margin:12px 0 16px; }}
.answer .ctx {{ font-size:.8rem; color:{MUTED}; text-transform:uppercase; letter-spacing:.1em; font-weight:700; }}
.answer .main {{ font:700 1.7rem/1.3 {SERIF}; color:{INK}; margin:8px 0 10px; }}
.answer .wp {{ display:inline-block; color:{BLUE}; font:800 1.35rem/1.2 {FONT}; margin:2px 10px 6px 0; }}
.answer .wp.neg {{ color:{ORANGE}; }}
.answer .detail {{ color:{INK2}; font-size:1.02rem; line-height:1.55; }}
.tag {{ display:inline-block; padding:.16rem .6rem; border-radius:6px; font-weight:700; font-size:.78rem; color:#fff;
  letter-spacing:.02em; }}
.verdict {{ background:var(--soft); border-radius:12px; padding:16px 20px; border:1px solid var(--line);
  font-size:1.03rem; line-height:1.6; margin:8px 0 12px; color:{INK2}; }}
.tile {{ background:#fff; border-radius:12px; padding:18px 20px; border:1px solid var(--line); height:100%; }}
.tile .num {{ font:700 2.2rem/1.1 {FONT}; color:{INK}; letter-spacing:-.02em; }}
.tile .lbl {{ font-size:.95rem; color:{INK2}; margin-top:.3rem; line-height:1.4; }}
.small {{ color:{MUTED}; font-size:.9rem; line-height:1.5; }}
.section-tag {{ font:700 .78rem/1 {FONT}; letter-spacing:.16em; text-transform:uppercase; color:{CARDINAL};
  margin:1.4rem 0 .1rem; }}
.chips {{ display:flex; flex-wrap:wrap; gap:8px; margin:0 0 10px; }}
.chip {{ background:var(--soft); border:1px solid var(--line); border-radius:8px; padding:6px 12px;
  font-size:.86rem; color:{INK2}; }}
.chip b {{ color:{INK}; }}

/* Streamlit chrome */
[data-testid="stTabs"] [role="tablist"] {{ gap:28px; border-bottom:1px solid var(--line); }}
[data-testid="stTab"] {{ padding:12px 0 !important; background:transparent !important; }}
[data-testid="stTab"] p {{ font-weight:600 !important; font-size:1.08rem !important; color:{MUTED}; }}
[data-testid="stTab"][aria-selected="true"] p {{ color:{INK}; }}
[data-baseweb="tab-highlight"] {{ background:{CARDINAL} !important; height:3px !important; }}
[data-baseweb="tab-border"] {{ display:none; }}
[data-testid="stVerticalBlockBorderWrapper"] {{ border-radius:14px !important; border-color:var(--line) !important; }}
[data-testid="stExpander"] details {{ border-radius:12px; border:1px solid var(--line); background:#fff; }}
[data-testid="stExpander"] summary p {{ font-weight:600; color:{INK}; }}
.stButton button {{ border-radius:10px; font-weight:600; border-color:var(--line); min-height:2.6rem; }}
.stButton button[kind="primary"] {{ background:{INK}; border-color:{INK}; }}
.stButton button[kind="primary"]:hover {{ background:{CARDINAL}; border-color:{CARDINAL}; }}
[data-baseweb="select"] > div {{ border-radius:10px !important; background:#fff !important; border-color:var(--line) !important; }}
[data-testid="stWidgetLabel"] p {{ font-weight:600 !important; color:{INK} !important; font-size:.92rem !important; }}
[data-testid="stVegaLiteChart"] {{ background:#fff; }}
</style>
"""


def inject():
    st.markdown(_CSS, unsafe_allow_html=True)


def hero(eyebrow, title, claim_html):
    st.markdown(f'<div class="mast"><div class="eyebrow">{escape(eyebrow)}</div><h1>{escape(title)}</h1>'
                f'<p>{claim_html}</p></div>', unsafe_allow_html=True)


def kpis(items):
    """items: (number, label, sub, color) tuples, rendered as a responsive row of cards."""
    cards = "".join(f'<div class="kpi" style="--c:{c}"><div class="num">{escape(n)}</div>'
                    f'<div class="lbl">{escape(lbl)}</div><div class="sub">{escape(sub)}</div></div>'
                    for n, lbl, sub, c in items)
    st.markdown(f'<div class="kpis" style="--n:{len(items)}">{cards}</div>', unsafe_allow_html=True)


def chips(items):
    html = "".join(f'<span class="chip">{escape(k)} <b>{escape(v)}</b></span>' for k, v in items)
    st.markdown(f'<div class="chips">{html}</div>', unsafe_allow_html=True)


def altair_theme(chart):
    return chart.configure_view(stroke=None).configure_axis(
        labelColor=MUTED, titleColor=INK2, labelFontSize=13, titleFontSize=13, labelFont="Inter",
        titleFont="Inter", titleFontWeight=600, domainColor=LINE, tickColor=LINE, gridColor=GRID).configure(
        background="#ffffff", font="Inter")
