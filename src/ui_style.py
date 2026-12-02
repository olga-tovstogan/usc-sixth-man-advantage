"""Visual layer for the Bench Trust page: type, color, cards, hero and KPI tiles.

Presentation only: nothing here reads data or computes a metric.
"""

from html import escape

import streamlit as st

CARDINAL, GOLD, NAVY = "#c8414b", "#f2c14e", "#162033"
BLUE, ORANGE, GRAY = "#338ced", "#e76624", "#5b6478"   # data colors, validated for the dark surface
INK, INK2, MUTED = "#f1f5f9", "#cbd5e1", "#8b96ab"
GRID, LINE, SOFT = "rgba(255,255,255,.07)", "rgba(255,255,255,.10)", "rgba(255,255,255,.04)"
SURFACE = "#111a2e"
FONT = '"Inter", system-ui, -apple-system, "Segoe UI", sans-serif'
SERIF = '"Source Serif 4", Georgia, "Times New Roman", serif'
HEAD = FONT

# Faint half-court lines behind the page: baseline, paint, free-throw circle, three-point arc, rim.
_COURT = ("data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 1500 940' fill='none' "
          "stroke='%23ffffff' stroke-opacity='0.022' stroke-width='3'>"
          "<rect x='570' y='20' width='360' height='570'/>"
          "<circle cx='750' cy='590' r='180'/>"
          "<path d='M90 20 V300 A670 670 0 0 0 1410 300 V20'/>"
          "<circle cx='750' cy='160' r='22'/><line x1='660' y1='120' x2='840' y2='120'/>"
          "<path d='M570 920 A180 180 0 0 1 930 920'/></svg>")

_CSS = f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&family=Source+Serif+4:opsz,wght@8..60,600;8..60,700&display=swap');
:root {{ --line:{LINE}; --soft:{SOFT}; --card:linear-gradient(180deg, rgba(255,255,255,.065), rgba(255,255,255,.025));
  --shadow:0 1px 0 rgba(255,255,255,.05) inset, 0 18px 40px rgba(0,0,0,.35); }}
html, body, .stApp, p, li, label, input, button, select, textarea,
[data-testid="stMarkdownContainer"] {{ font-family:{FONT}; }}
.stApp {{ color:{INK}; font-feature-settings:"tnum" 1;
  background:
    url("{_COURT}") center 40px / min(1500px, 100%) auto no-repeat,
    radial-gradient(1100px 620px at 88% -8%, rgba(120,160,220,.10), transparent 62%),
    linear-gradient(180deg, #1c2840 0%, {NAVY} 50%, #141c2d 100%) fixed; }}
header[data-testid="stHeader"] {{ background:transparent; height:0; }}
.stAppDeployButton, [data-testid="stToolbar"], [data-testid="stDecoration"] {{ display:none !important; }}
.block-container {{ max-width:1260px; padding-top:1.8rem; padding-bottom:4rem; }}
h1, h2, h3, h4 {{ font-family:{FONT} !important; letter-spacing:-.015em; color:{INK} !important; }}
h2 {{ font-family:{SERIF} !important; font-size:2rem !important; font-weight:700 !important; line-height:1.2 !important;
  padding-top:.2rem !important; }}
h3 {{ font-size:1.25rem !important; font-weight:700 !important; }}
h4 {{ font-size:1.05rem !important; font-weight:700 !important; }}
.stMarkdown p, .stMarkdown li {{ font-size:1.05rem; line-height:1.6; color:{INK2}; }}
.stMarkdown b, .stMarkdown strong {{ color:{INK}; font-weight:650; }}
[data-testid="stCaptionContainer"] p {{ color:{MUTED} !important; font-size:.92rem !important; }}
@media (prefers-reduced-motion: reduce) {{ * {{ animation:none !important; transition:none !important; }} }}

/* Masthead */
.mast {{ padding:6px 0 18px; }}
.mast .eyebrow {{ font:700 .8rem/1 {FONT}; letter-spacing:.18em; text-transform:uppercase; color:{GOLD}; }}
.mast h1 {{ font-family:{SERIF} !important; font-size:3.4rem; line-height:1.03; font-weight:700; margin:.6rem 0 .7rem;
  padding:0; letter-spacing:-.02em;
  background:linear-gradient(90deg, #ffffff 0%, #ffffff 55%, {GOLD} 100%); -webkit-background-clip:text; background-clip:text;
  -webkit-text-fill-color:transparent; }}
.mast p {{ font-size:1.3rem; line-height:1.5; color:{INK2}; max-width:900px; margin:0; }}

/* Start here */
.hint {{ padding:10px 16px; border-radius:12px; border:1px solid rgba(242,193,78,.35); background:rgba(242,193,78,.08);
  font-size:1.02rem; line-height:1.45; color:{INK}; }}
.hint b {{ color:{GOLD}; }}
[data-testid="stPopoverBody"] .glossary {{ grid-template-columns:1fr; min-width:340px; }}
.panel {{ background:var(--card); border:1px solid var(--line); border-radius:18px; box-shadow:var(--shadow);
  backdrop-filter:blur(6px); }}
.step {{ padding:18px 20px; height:100%; }}
.step .n {{ display:inline-flex; align-items:center; justify-content:center; width:30px; height:30px; border-radius:50%;
  background:{GOLD}; color:{NAVY}; font:800 .95rem/1 {FONT}; margin-right:10px; }}
.step .t {{ font:700 1.08rem/1.3 {FONT}; color:{INK}; }}
.step .d {{ font-size:.95rem; line-height:1.5; color:{INK2}; margin-top:8px; }}
.step .go {{ font:600 .85rem/1 {FONT}; color:{GOLD}; margin-top:10px; letter-spacing:.02em; }}
.glossary {{ display:grid; grid-template-columns:repeat(5, 1fr); gap:10px; margin:10px 0 6px; }}
@media (max-width:1000px) {{ .glossary {{ grid-template-columns:1fr 1fr; }} }}
.term {{ border:1px solid var(--line); border-radius:12px; padding:12px 14px; background:var(--soft); }}
.term b {{ display:block; font:700 .9rem/1.3 {FONT}; color:{INK}; }}
.term span {{ display:block; font-size:.86rem; line-height:1.45; color:{MUTED}; margin-top:4px; }}
.label {{ font:700 .8rem/1 {FONT}; letter-spacing:.18em; text-transform:uppercase; color:{MUTED}; margin:26px 0 10px; }}

/* Headline numbers */
.kpis {{ display:grid; grid-template-columns:repeat(var(--n, 3), 1fr); gap:14px; margin:6px 0 24px; }}
@media (max-width:900px) {{ .kpis {{ grid-template-columns:1fr; }} }}
.kpi {{ background:var(--card); border:1px solid var(--line); border-radius:18px; padding:22px 24px 20px;
  box-shadow:var(--shadow); position:relative; overflow:hidden; }}
.kpi::before {{ content:""; position:absolute; inset:0 0 auto 0; height:3px; background:var(--c); }}
.kpi::after {{ content:""; position:absolute; right:-60px; top:-60px; width:180px; height:180px; border-radius:50%;
  background:radial-gradient(circle, var(--c), transparent 70%); opacity:.08; }}
.kpi .num {{ font:800 2.6rem/1.05 {FONT}; color:#fff; letter-spacing:-.02em; }}
.kpi .lbl {{ font-size:1rem; color:{INK}; margin-top:10px; line-height:1.4; font-weight:600; }}
.kpi .sub {{ font-size:.88rem; color:{MUTED}; margin-top:6px; line-height:1.45; }}

/* Tab guide and next step */
.howto {{ display:flex; flex-wrap:wrap; gap:10px; margin:6px 0 16px; }}
.howto div {{ flex:1 1 220px; border:1px solid var(--line); border-radius:12px; padding:10px 14px; background:var(--soft);
  font-size:.95rem; line-height:1.45; color:{INK2}; }}
.howto div b {{ color:{GOLD}; margin-right:6px; }}
.next {{ margin:28px 0 8px; padding:16px 20px; border-radius:14px; border:1px solid rgba(242,193,78,.35);
  background:linear-gradient(90deg, rgba(242,193,78,.12), rgba(242,193,78,.02)); color:{INK}; font-size:1.02rem; }}
.next b {{ color:{GOLD}; }}

/* Cards */
.answer {{ background:var(--card); border-radius:18px; padding:24px 28px; border:1px solid var(--line); box-shadow:var(--shadow);
  border-left:4px solid var(--c, {BLUE}); margin:12px 0 16px; }}
.answer .ctx {{ font-size:.8rem; color:{MUTED}; text-transform:uppercase; letter-spacing:.12em; font-weight:700; }}
.answer .main {{ font:700 1.9rem/1.25 {SERIF}; color:#fff; margin:8px 0 10px; }}
.answer .wp {{ display:inline-block; color:#fff; background:var(--c, {BLUE}); border-radius:10px; padding:6px 12px;
  font:800 1.2rem/1.2 {FONT}; margin:2px 10px 8px 0; }}
.answer .wp.neg {{ background:{ORANGE}; }}
.answer .detail {{ color:{INK2}; font-size:1.04rem; line-height:1.55; }}
.tag {{ display:inline-block; padding:.18rem .6rem; border-radius:6px; font-weight:700; font-size:.78rem; color:#fff; }}
.verdict {{ background:var(--card); border-radius:14px; padding:16px 20px; border:1px solid var(--line); box-shadow:var(--shadow);
  font-size:1.04rem; line-height:1.6; margin:8px 0 12px; color:{INK2}; }}
.verdict b {{ color:#fff; }}
.tile {{ background:var(--card); border-radius:14px; padding:18px 20px; border:1px solid var(--line); height:100%; }}
.tile .num {{ font:800 2.2rem/1.1 {FONT}; color:#fff; }}
.tile .lbl {{ font-size:.95rem; color:{INK2}; margin-top:.3rem; line-height:1.4; }}
.small {{ color:{MUTED}; font-size:.92rem; line-height:1.5; }}
.section-tag {{ font:700 .8rem/1 {FONT}; letter-spacing:.18em; text-transform:uppercase; color:{GOLD}; margin:1.2rem 0 .1rem; }}
.chips {{ display:flex; flex-wrap:wrap; gap:8px; margin:0 0 10px; }}
.chip {{ background:var(--soft); border:1px solid var(--line); border-radius:8px; padding:6px 12px; font-size:.86rem; color:{INK2}; }}
.chip b {{ color:#fff; }}

/* Streamlit chrome */
[data-testid="stTabs"] [role="tablist"] {{ gap:10px; border-bottom:none; padding:6px; border-radius:16px;
  background:rgba(255,255,255,.04); border:1px solid var(--line); overflow-x:auto; }}
[data-testid="stTab"] {{ padding:12px 18px !important; border-radius:11px; background:transparent; }}
[data-testid="stTab"] p {{ font-weight:600 !important; font-size:1.05rem !important; color:{MUTED}; white-space:nowrap; }}
[data-testid="stTab"]:hover p {{ color:{INK}; }}
[data-testid="stTab"][aria-selected="true"] {{ background:{GOLD} !important; }}
[data-testid="stTab"][aria-selected="true"] p {{ color:{NAVY} !important; font-weight:700 !important; }}
[data-baseweb="tab-highlight"], [data-baseweb="tab-border"] {{ display:none !important; }}
[data-testid="stVerticalBlockBorderWrapper"] {{ border-radius:16px !important; border-color:var(--line) !important; }}
[data-testid="stExpander"] details {{ border-radius:14px; border:1px solid var(--line); background:var(--soft); }}
[data-testid="stExpander"] summary p {{ font-weight:600; color:{INK}; }}
.stButton button, .stDownloadButton button {{ border-radius:11px; font-weight:600; min-height:2.7rem;
  background:rgba(255,255,255,.05); border:1px solid var(--line); color:{INK}; }}
.stButton button:hover, .stDownloadButton button:hover {{ border-color:{GOLD}; color:{GOLD}; }}
.stButton button[kind="primary"] {{ background:{GOLD}; border-color:{GOLD}; color:{NAVY}; }}
.stButton button[kind="primary"] p {{ color:{NAVY}; font-weight:700; }}
.stButton button[kind="primary"]:hover {{ background:#ffd36b; color:{NAVY}; }}
[data-baseweb="select"] > div {{ border-radius:11px !important; background:rgba(255,255,255,.06) !important;
  border-color:var(--line) !important; }}
[data-testid="stWidgetLabel"] p {{ font-weight:600 !important; color:{INK} !important; font-size:.95rem !important; }}
[data-testid="stMetricValue"] {{ color:#fff; }}
</style>
"""


def inject():
    st.markdown(_CSS, unsafe_allow_html=True)


def hero(eyebrow, title, claim_html):
    st.markdown(f'<div class="mast"><div class="eyebrow">{escape(eyebrow)}</div><h1>{escape(title)}</h1>'
                f'<p>{claim_html}</p></div>', unsafe_allow_html=True)


def start_here(steps):
    """steps: (number, title, text, go) tuples, rendered as numbered cards."""
    cards = "".join(f'<div class="panel step"><span class="n">{escape(n)}</span><span class="t">{escape(t)}</span>'
                    f'<div class="d">{d}</div>{f"<div class=go>{escape(go)}</div>" if go else ""}</div>'
                    for n, t, d, go in steps)
    st.markdown(f'<div style="display:grid;grid-template-columns:repeat({len(steps)},1fr);gap:14px">{cards}</div>',
                unsafe_allow_html=True)


def glossary(terms):
    html = "".join(f'<div class="term"><b>{escape(k)}</b><span>{escape(v)}</span></div>' for k, v in terms)
    st.markdown(f'<div class="glossary">{html}</div>', unsafe_allow_html=True)


def label(text):
    st.markdown(f'<div class="label">{escape(text)}</div>', unsafe_allow_html=True)


def howto(steps):
    html = "".join(f'<div><b>{i}</b>{s}</div>' for i, s in enumerate(steps, 1))
    st.markdown(f'<div class="howto">{html}</div>', unsafe_allow_html=True)


def next_step(html):
    st.markdown(f'<div class="next"><b>Next step →</b> {html}</div>', unsafe_allow_html=True)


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
        background="transparent", font="Inter").configure_legend(labelColor=INK2, titleColor=INK2)
