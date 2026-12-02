"""Visual layer for the Bench Trust page: type, color, cards, hero and KPI tiles.

Presentation only: nothing here reads data or computes a metric.
"""

from html import escape

import streamlit as st

# "Hardwood": maple floor, court navy, ball orange, court blue. Data colors validated on the maple surface.
CARDINAL, GOLD, NAVY = "#b8521d", "#f2b544", "#1b2638"
BLUE, ORANGE, GRAY = "#1f6fb5", "#e2692a", "#b9b2a6"
INK, INK2, MUTED = "#1b2638", "#46505e", "#7c8494"
GRID, LINE, SOFT = "#ede5d7", "#e6dbc8", "#f7f1e6"
SURFACE, MAPLE = "#ffffff", "#faf6ef"
EYEBROW = "#b8521d"   # darker ball orange for small caps text on maple
FONT = '"Inter", system-ui, -apple-system, "Segoe UI", sans-serif'
SERIF = '"Source Serif 4", Georgia, "Times New Roman", serif'
HEAD = FONT

# Faint half-court lines behind the page, like the markings on a hardwood floor.
_COURT = ("data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 1500 940' fill='none' "
          "stroke='%23b8521d' stroke-opacity='0.07' stroke-width='3'>"
          "<rect x='570' y='20' width='360' height='570'/>"
          "<circle cx='750' cy='590' r='180'/>"
          "<path d='M90 20 V300 A670 670 0 0 0 1410 300 V20'/>"
          "<circle cx='750' cy='160' r='22'/><line x1='660' y1='120' x2='840' y2='120'/>"
          "<path d='M570 920 A180 180 0 0 1 930 920'/></svg>")

# Basketball texture for buttons: seams over a pebbled orange ball.
_SEAMS = ("data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 200 60' "
          "preserveAspectRatio='none' fill='none' stroke='%23331405' stroke-opacity='0.55' stroke-width='2'>"
          ""
          "<path d='M40 0 C70 20 70 40 40 60'/><path d='M160 0 C130 20 130 40 160 60'/></svg>")
BALL = (f'url("{_SEAMS}") center / 100% 100% no-repeat, '
        "radial-gradient(rgba(60,20,0,.22) 0.9px, transparent 1.3px) 0 0 / 4px 4px, "
        "radial-gradient(circle at 30% 25%, #f39a55 0%, #e0712c 45%, #b9531b 100%)")

_CSS = f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&family=Source+Serif+4:opsz,wght@8..60,600;8..60,700&display=swap');
:root {{ --line:{LINE}; --soft:{SOFT}; --card:{SURFACE};
  --shadow:0 1px 2px rgba(80,55,25,.06), 0 10px 26px rgba(80,55,25,.08); }}
html, body, .stApp, p, li, label, input, button, select, textarea,
[data-testid="stMarkdownContainer"] {{ font-family:{FONT}; }}
.stApp {{ color:{INK}; font-feature-settings:"tnum" 1;
  background:
    url("{_COURT}") center 40px / min(1500px, 100%) auto no-repeat,
    radial-gradient(1000px 520px at 90% -10%, rgba(226,105,42,.10), transparent 62%),
    radial-gradient(900px 520px at -10% 0%, rgba(31,111,181,.07), transparent 60%),
    linear-gradient(180deg, {MAPLE} 0%, #f5eee2 100%) fixed; }}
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
.mast .eyebrow {{ font:700 .8rem/1 {FONT}; letter-spacing:.18em; text-transform:uppercase; color:{EYEBROW}; }}
.mast h1 {{ font-family:{SERIF} !important; font-size:3.4rem; line-height:1.03; font-weight:700; margin:.6rem 0 .7rem;
  padding:0; letter-spacing:-.02em; color:{INK}; }}
.mast h1::after {{ content:""; display:block; width:84px; height:5px; border-radius:3px; margin-top:.7rem;
  background:linear-gradient(90deg, {ORANGE}, {BLUE}); }}
.mast p {{ font-size:1.25rem; line-height:1.5; color:{INK2}; max-width:900px; margin:0; }}

.panel {{ background:var(--card); border:1px solid var(--line); border-radius:18px; box-shadow:var(--shadow); }}
.step {{ padding:18px 20px; height:100%; }}
.step .n {{ display:inline-flex; align-items:center; justify-content:center; width:30px; height:30px; border-radius:50%;
  background:{ORANGE}; color:#fff; font:800 .95rem/1 {FONT}; margin-right:10px; }}
.step .t {{ font:700 1.08rem/1.3 {FONT}; color:{INK}; }}
.step .d {{ font-size:.95rem; line-height:1.5; color:{INK2}; margin-top:8px; }}
.step .go {{ font:600 .85rem/1 {FONT}; color:{EYEBROW}; margin-top:10px; }}
.glossary {{ display:grid; grid-template-columns:repeat(5, 1fr); gap:10px; margin:10px 0 6px; }}
@media (max-width:1000px) {{ .glossary {{ grid-template-columns:1fr 1fr; }} }}
[data-testid="stPopoverBody"] .glossary {{ grid-template-columns:1fr; min-width:340px; }}
.term {{ border:1px solid var(--line); border-radius:12px; padding:12px 14px; background:{SOFT}; }}
.term b {{ display:block; font:700 .92rem/1.3 {FONT}; color:{INK}; }}
.term span {{ display:block; font-size:.88rem; line-height:1.45; color:{INK2}; margin-top:4px; }}
.label {{ font:700 .8rem/1 {FONT}; letter-spacing:.18em; text-transform:uppercase; color:{MUTED}; margin:26px 0 10px; }}

/* Headline numbers */
.kpis {{ display:grid; grid-template-columns:repeat(var(--n, 3), 1fr); gap:14px; margin:6px 0 24px; }}
@media (max-width:900px) {{ .kpis {{ grid-template-columns:1fr; }} }}
.kpi .lbl .short {{ display:none; }}

/* Phones (640px and narrower): compact headline strip, short tab names, phone-only chart versions */
@media (min-width:641px) {{ [class*="st-key-narrow_"] {{ display:none !important; }} }}
@media (max-width:640px) {{
  [class*="st-key-wide_"] {{ display:none !important; }}
  .kpis.compact {{ grid-template-columns:repeat(var(--n, 3), 1fr); gap:8px; margin:4px 0 16px; }}
  .kpis.compact .kpi {{ padding:12px 10px 10px; border-radius:14px; }}
  .kpis.compact .kpi::after {{ display:none; }}
  .kpis.compact .num {{ font-size:1.35rem; }}
  .kpis.compact .lbl {{ font-size:.78rem; margin-top:4px; line-height:1.3; }}
  .kpis.compact .lbl .long, .kpis.compact .sub {{ display:none; }}
  .kpis.compact .lbl .short {{ display:inline; }}
  .st-key-main_tabs [role="tab"] p {{ font-size:0 !important; }}
  .st-key-main_tabs [role="tab"] {{ padding:10px 7px !important; }}
  .st-key-main_tabs [role="tablist"] {{ gap:2px !important; padding:4px !important; }}
  .st-key-main_tabs [role="tab"] p::after {{ font-size:.8rem; }}
  .st-key-main_tabs [role="tab"]:nth-child(1) p::after {{ content:"1 · Live call"; }}
  .st-key-main_tabs [role="tab"]:nth-child(2) p::after {{ content:"2 · Pregame"; }}
  .st-key-main_tabs [role="tab"]:nth-child(3) p::after {{ content:"3 · Watch"; }}
  .st-key-main_tabs [role="tab"]:nth-child(4) p::after {{ content:"4 · Season"; }}
}}
.quadkey {{ display:grid; grid-template-columns:1fr 1fr; gap:6px; margin:4px 0 8px; font-size:.82rem; line-height:1.3; }}
.quadkey div {{ border:1px solid var(--line); border-radius:8px; padding:6px 8px; background:{SURFACE}; color:{INK2}; }}
.kpi {{ background:var(--card); border:1px solid var(--line); border-radius:18px; padding:22px 24px 20px;
  box-shadow:var(--shadow); position:relative; overflow:hidden; }}
.kpi::before {{ content:""; position:absolute; inset:0 0 auto 0; height:4px; background:var(--c); }}
.kpi::after {{ content:""; position:absolute; right:-70px; top:-70px; width:190px; height:190px; border-radius:50%;
  background:radial-gradient(circle, var(--c), transparent 70%); opacity:.08; }}
.kpi .num {{ font:800 2.6rem/1.05 {FONT}; color:{INK}; letter-spacing:-.02em; }}
.kpi .lbl {{ font-size:1rem; color:{INK}; margin-top:10px; line-height:1.4; font-weight:600; }}
.kpi .sub {{ font-size:.88rem; color:{MUTED}; margin-top:6px; line-height:1.45; }}

.howto {{ display:flex; flex-wrap:wrap; gap:10px; margin:6px 0 16px; }}
.howto div {{ flex:1 1 220px; border:1px solid var(--line); border-radius:12px; padding:10px 14px; background:{SURFACE};
  font-size:.95rem; line-height:1.45; color:{INK2}; }}
.howto div b {{ color:{EYEBROW}; margin-right:6px; }}
.next {{ margin:28px 0 8px; padding:16px 20px; border-radius:14px; border:1px solid rgba(226,105,42,.35);
  background:linear-gradient(90deg, rgba(226,105,42,.10), rgba(226,105,42,.02)); color:{INK}; font-size:1.02rem; }}
.next b {{ color:{EYEBROW}; }}

/* Cards */
.answer {{ background:var(--card); border-radius:18px; padding:24px 28px; border:1px solid var(--line); box-shadow:var(--shadow);
  border-left:5px solid var(--c, {BLUE}); margin:12px 0 16px; }}
.answer .ctx {{ font-size:.8rem; color:{MUTED}; text-transform:uppercase; letter-spacing:.12em; font-weight:700; }}
.answer .main {{ font:700 1.9rem/1.25 {SERIF}; color:{INK}; margin:8px 0 10px; }}
.answer .wp {{ display:inline-block; color:#fff; background:var(--c, {BLUE}); border-radius:10px; padding:6px 12px;
  font:800 1.2rem/1.2 {FONT}; margin:2px 10px 8px 0; }}
.answer .wp.neg {{ background:{ORANGE}; }}
.answer .detail {{ color:{INK2}; font-size:1.04rem; line-height:1.55; }}
.tag {{ display:inline-block; padding:.18rem .6rem; border-radius:6px; font-weight:700; font-size:.78rem; color:#fff; }}
.verdict {{ background:var(--card); border-radius:14px; padding:16px 20px; border:1px solid var(--line); box-shadow:var(--shadow);
  font-size:1.04rem; line-height:1.6; margin:8px 0 12px; color:{INK2}; }}
.verdict b {{ color:{INK}; }}
.tile {{ background:var(--card); border-radius:14px; padding:18px 20px; border:1px solid var(--line); height:100%; }}
.tile .num {{ font:800 2.2rem/1.1 {FONT}; color:{INK}; }}
.tile .lbl {{ font-size:.95rem; color:{INK2}; margin-top:.3rem; line-height:1.4; }}
.small {{ color:{MUTED}; font-size:.92rem; line-height:1.5; }}
.section-tag {{ font:700 .8rem/1 {FONT}; letter-spacing:.18em; text-transform:uppercase; color:{EYEBROW}; margin:1.2rem 0 .1rem; }}
.chips {{ display:flex; flex-wrap:wrap; gap:8px; margin:0 0 10px; }}
.chip {{ background:{SURFACE}; border:1px solid var(--line); border-radius:8px; padding:6px 12px; font-size:.86rem; color:{INK2}; }}
.chip b {{ color:{INK}; }}

/* Streamlit chrome */
[data-testid="stTabs"] [role="tablist"] {{ gap:10px; border-bottom:none; padding:6px; border-radius:16px;
  background:{SURFACE}; border:1px solid var(--line); box-shadow:var(--shadow); overflow-x:auto; }}
[data-testid="stTab"] {{ padding:12px 18px !important; border-radius:11px; background:transparent; }}
[data-testid="stTab"] p {{ font-weight:600 !important; font-size:1.05rem !important; color:{MUTED}; white-space:nowrap; }}
[data-testid="stTab"]:hover p {{ color:{INK}; }}
[data-testid="stTab"][aria-selected="true"] {{ background:{NAVY} !important; }}
[data-testid="stTab"][aria-selected="true"] p {{ color:#fff !important; font-weight:700 !important; }}
[data-baseweb="tab-highlight"], [data-baseweb="tab-border"] {{ display:none !important; }}
[data-testid="stVerticalBlockBorderWrapper"] {{ border-radius:16px !important; border-color:var(--line) !important; }}
[data-testid="stExpander"] details {{ border-radius:14px; border:1px solid var(--line); background:{SURFACE}; }}
[data-testid="stExpander"] summary p {{ font-weight:600; color:{INK}; }}
.stButton button, .stDownloadButton button {{ border-radius:11px; font-weight:600; min-height:2.7rem;
  background:{SURFACE}; border:1px solid var(--line); color:{INK}; box-shadow:0 1px 2px rgba(80,55,25,.06); }}
.stButton button:hover, .stDownloadButton button:hover {{ border-color:{ORANGE}; color:{EYEBROW}; }}
.stButton button[kind="primary"] {{ background:{ORANGE}; border-color:{ORANGE}; color:#fff; }}
.stButton button[kind="primary"] p {{ color:#fff; font-weight:700; }}
.stButton button[kind="primary"]:hover {{ background:{EYEBROW}; border-color:{EYEBROW}; color:#fff; }}
.stButton button[kind="primary"]:disabled {{ background:{ORANGE}; opacity:.35; cursor:not-allowed; }}
/* Basketball texture on the "How to use it" button only */
.st-key-how_to_use button {{ background:{BALL} !important; border:1px solid #8f3f14 !important; color:#fff;
  box-shadow:inset 0 -2px 0 rgba(0,0,0,.18), 0 2px 6px rgba(120,50,10,.25); }}
.st-key-how_to_use button p {{ color:#fff !important; font-weight:700; text-shadow:0 1px 2px rgba(40,12,0,.75); }}
.st-key-how_to_use button:hover {{ background:{BALL} !important; filter:brightness(1.08); border-color:#6e2f0d; color:#fff; }}
[data-baseweb="select"] > div {{ border-radius:11px !important; background:{SURFACE} !important;
  border-color:var(--line) !important; }}
[data-testid="stWidgetLabel"] p {{ font-weight:600 !important; color:{INK} !important; font-size:.95rem !important; }}
[data-testid="stMetricValue"] {{ color:{INK}; }}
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


def kpis(items, short=None):
    """items: (number, label, sub, color) tuples, rendered as a responsive row of cards.
    short: optional phone labels, one per item; on phones the cards then shrink into one row."""
    short = short or [None] * len(items)
    cards = "".join(f'<div class="kpi" style="--c:{c}"><div class="num">{escape(n)}</div>'
                    f'<div class="lbl"><span class="long">{escape(lbl)}</span>'
                    + (f'<span class="short">{escape(sh)}</span>' if sh else "") + '</div>'
                    + (f'<div class="sub">{escape(sub)}</div>' if sub else "") + '</div>'
                    for (n, lbl, sub, c), sh in zip(items, short))
    cls = "kpis compact" if any(short) else "kpis"
    st.markdown(f'<div class="{cls}" style="--n:{len(items)}">{cards}</div>', unsafe_allow_html=True)


def by_width(key, wide, narrow):
    """Draw wide() on laptops and narrow() on phones (640px and narrower); CSS hides the other one."""
    with st.container(key=f"wide_{key}"):
        wide()
    with st.container(key=f"narrow_{key}"):
        narrow()


def chips(items):
    html = "".join(f'<span class="chip">{escape(k)} <b>{escape(v)}</b></span>' for k, v in items)
    st.markdown(f'<div class="chips">{html}</div>', unsafe_allow_html=True)


def altair_theme(chart):
    return chart.configure_view(stroke=None).configure_axis(
        labelColor=MUTED, titleColor=INK2, labelFontSize=13, titleFontSize=13, labelFont="Inter",
        titleFont="Inter", titleFontWeight=600, domainColor=LINE, tickColor=LINE, gridColor=GRID).configure(
        background="transparent", font="Inter").configure_legend(labelColor=INK2, titleColor=INK2)
