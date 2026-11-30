"""Visual layer for the Bench Trust page: type, color, cards, hero and KPI tiles.

Presentation only: nothing here reads data or computes a metric.
"""

from html import escape

import streamlit as st

CARDINAL, GOLD, NAVY = "#8c1d24", "#f2c14e", "#14213d"
BLUE, ORANGE, GRAY = "#2a78d6", "#eb6834", "#c3c2b7"
INK, INK2, MUTED, GRID = "#111111", "#4a4944", "#898781", "#e6e4dc"
FONT = '"Inter", system-ui, -apple-system, "Segoe UI", sans-serif'
HEAD = '"Plus Jakarta Sans", ' + FONT

_CSS = f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=Plus+Jakarta+Sans:wght@600;700;800&display=swap');
:root {{ --card:#fff; --line:rgba(17,17,17,.08); --ease:cubic-bezier(.2,.7,.2,1);
  --shadow:0 1px 2px rgba(20,33,61,.06),0 6px 18px rgba(20,33,61,.07);
  --shadow-hover:0 2px 4px rgba(20,33,61,.08),0 12px 30px rgba(20,33,61,.13); }}
html, body, .stApp, p, li, label, input, button, select {{ font-family:{FONT}; }}
.stApp {{ background:#f7f6f2; color:{INK}; }}
.block-container {{ max-width:1180px; padding-top:2.2rem; }}
h1, h2, h3, h4 {{ font-family:{HEAD} !important; letter-spacing:-.02em; color:{NAVY} !important; }}
h2 {{ font-size:1.5rem !important; font-weight:800 !important; }}
h3 {{ font-size:1.18rem !important; font-weight:700 !important; }}
.stMarkdown p, .stMarkdown li {{ font-size:1.02rem; line-height:1.55; }}
@keyframes fadeUp {{ from {{opacity:0; transform:translateY(8px);}} to {{opacity:1; transform:none;}} }}
[data-testid="stElementContainer"] {{ animation:fadeUp .45s var(--ease) both; }}
@media (prefers-reduced-motion: reduce) {{ * {{ animation:none !important; transition:none !important; }} }}

.hero {{ border-radius:22px; padding:26px 32px 24px; color:#fff; margin-bottom:16px;
  background:radial-gradient(circle at 90% 10%, rgba(242,193,78,.42), transparent 34%),
             linear-gradient(130deg, #1b1f3b 0%, {NAVY} 42%, {CARDINAL} 100%);
  box-shadow:0 14px 36px rgba(20,33,61,.28); }}
.hero .eyebrow {{ font:700 .74rem/1 {FONT}; letter-spacing:.16em; text-transform:uppercase; color:{GOLD};
  margin-bottom:12px; }}
.hero h1 {{ color:#fff !important; font-size:2.5rem; line-height:1.08; margin:0 0 10px; padding:0; }}
.hero p {{ color:rgba(255,255,255,.9); font-size:1.12rem; font-weight:500; max-width:820px; margin:0; }}
.hero b {{ color:{GOLD}; }}

.kpis {{ display:grid; grid-template-columns:repeat(4, 1fr); gap:12px; margin:2px 0 14px; }}
@media (max-width:900px) {{ .kpis {{ grid-template-columns:1fr 1fr; }} }}
.kpi {{ background:var(--card); border:1px solid var(--line); border-radius:16px; padding:16px 18px;
  box-shadow:var(--shadow); border-top:4px solid var(--c); transition:transform .25s var(--ease), box-shadow .25s var(--ease); }}
.kpi:hover {{ transform:translateY(-3px); box-shadow:var(--shadow-hover); }}
.kpi .num {{ font:800 2rem/1.05 {HEAD}; color:{NAVY}; }}
.kpi .lbl {{ font-size:.92rem; color:{INK2}; margin-top:6px; line-height:1.4; font-weight:500; }}
.kpi .sub {{ font-size:.8rem; color:{MUTED}; margin-top:4px; }}

.answer {{ background:var(--card); border-radius:18px; padding:20px 24px; box-shadow:var(--shadow);
  border:1px solid var(--line); border-left:6px solid var(--c, {BLUE}); margin:10px 0 14px; }}
.answer .ctx {{ font-size:.85rem; color:{MUTED}; text-transform:uppercase; letter-spacing:.08em; font-weight:700; }}
.answer .main {{ font:700 1.45rem/1.35 {HEAD}; color:{NAVY}; margin:6px 0 8px; }}
.answer .wp {{ display:inline-block; background:#eef4fd; color:{BLUE}; border-radius:12px; padding:8px 14px;
  font:800 1.25rem/1.2 {HEAD}; margin:4px 10px 6px 0; }}
.answer .wp.neg {{ background:#fdf0ea; color:{ORANGE}; }}
.answer .detail {{ color:{INK2}; font-size:1rem; line-height:1.5; }}
.tag {{ display:inline-block; padding:.18rem .65rem; border-radius:999px; font-weight:700; font-size:.82rem; color:#fff; }}
.verdict {{ background:var(--card); border-radius:16px; padding:16px 20px; border:1px solid var(--line);
  box-shadow:var(--shadow); font-size:1.05rem; line-height:1.6; margin:6px 0 10px; }}
.tile {{ background:var(--card); border-radius:16px; padding:16px 18px; border:1px solid var(--line);
  box-shadow:var(--shadow); height:100%; }}
.tile .num {{ font:800 2.2rem/1.1 {HEAD}; color:{NAVY}; }}
.tile .lbl {{ font-size:.95rem; color:{INK2}; margin-top:.3rem; line-height:1.4; }}
.small {{ color:{INK2}; font-size:.92rem; line-height:1.5; }}
.section-tag {{ display:inline-block; background:{NAVY}; color:#fff; font-weight:700; font-size:.78rem;
  letter-spacing:.06em; text-transform:uppercase; padding:.3rem .8rem; border-radius:999px; margin:.4rem 0 .4rem; }}
.chips {{ display:flex; flex-wrap:wrap; gap:8px; margin:0 0 10px; }}
.chip {{ background:var(--card); border:1px solid var(--line); border-radius:999px; padding:6px 13px;
  font-size:.84rem; color:{INK2}; box-shadow:var(--shadow); }}
.chip b {{ color:{NAVY}; }}

[data-testid="stTabs"] [role="tablist"] {{ gap:6px; border-bottom:1px solid var(--line); }}
[data-testid="stTab"] {{ border-radius:12px 12px 0 0; padding:10px 18px !important; }}
[data-testid="stTab"] p {{ font-family:{HEAD}; font-weight:800 !important; font-size:1.08rem !important; color:{INK2}; }}
[data-testid="stTab"][aria-selected="true"] p {{ color:{CARDINAL}; }}
[data-testid="stTab"]:hover {{ background:rgba(140,29,36,.06); }}
[data-testid="stVerticalBlockBorderWrapper"] {{ border-radius:18px !important; background:var(--card);
  box-shadow:var(--shadow); }}
[data-testid="stExpander"] details {{ border-radius:14px; border:1px solid var(--line); background:var(--card); }}
[data-testid="stExpander"] summary p {{ font-weight:700; }}
.stButton button {{ border-radius:11px; font-weight:600; }}
[data-baseweb="select"] > div {{ border-radius:10px !important; }}
</style>
"""


def inject():
    st.markdown(_CSS, unsafe_allow_html=True)


def hero(eyebrow, title, claim_html):
    st.markdown(f'<div class="hero"><div class="eyebrow">{escape(eyebrow)}</div><h1>{escape(title)}</h1>'
                f'<p>{claim_html}</p></div>', unsafe_allow_html=True)


def kpis(items):
    """items: (number, label, sub, color) tuples, rendered as a responsive row of cards."""
    cards = "".join(f'<div class="kpi" style="--c:{c}"><div class="num">{escape(n)}</div>'
                    f'<div class="lbl">{escape(lbl)}</div><div class="sub">{escape(sub)}</div></div>'
                    for n, lbl, sub, c in items)
    st.markdown(f'<div class="kpis">{cards}</div>', unsafe_allow_html=True)


def chips(items):
    html = "".join(f'<span class="chip">{escape(k)} <b>{escape(v)}</b></span>' for k, v in items)
    st.markdown(f'<div class="chips">{html}</div>', unsafe_allow_html=True)


def altair_theme(chart):
    return chart.configure_view(stroke=None).configure_axis(
        labelColor=INK2, titleColor=INK2, labelFontSize=12, titleFontSize=13, labelFont="Inter",
        titleFont="Inter", domainColor=GRAY, tickColor=GRAY, gridColor=GRID)
