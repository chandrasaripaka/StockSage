"""Look and feel: colours, CSS, number formats and small HTML building blocks."""
from base64 import b64encode
from html import escape

import plotly.graph_objects as go
import streamlit as st

BG, PANEL, RAISED, LINE = "#0B0E13", "#11151C", "#161B23", "#232A35"
TEXT, MUTED = "#E8ECF1", "#8D97A5"
ACCENT, UP, DOWN, WARN = "#4C8DFF", "#16B98A", "#F0525F", "#D28E05"
SERIES = ["#338CED", "#E76624", "#00A888", "#D28E05", "#E24D8B", "#0AAC23", "#9887EF", "#EB6263"]

CSS = f"""
<style>
[data-testid="stHeader"], [data-testid="stSidebar"], [data-testid="stSidebarCollapsedControl"] {{ display: none; }}
[data-testid="stMainBlockContainer"] {{ padding: 0.9rem 1.5rem 3rem; max-width: 1720px; }}
[data-testid="stVerticalBlock"] {{ gap: 0.75rem; }}
[data-testid="stHorizontalBlock"] {{ gap: 0.75rem; }}
h1, h2, h3 {{ letter-spacing: -0.01em; }}
h2 {{ font-size: 1.35rem !important; padding: 0.2rem 0 !important; }}
h3 {{ font-size: 1rem !important; padding: 0 !important; font-weight: 600 !important; }}
[data-testid="stMarkdownContainer"]:has(h3) {{ margin-bottom: 0; }}
[data-testid="stCaptionContainer"] {{ color: {MUTED}; opacity: 1; }}
[data-testid="stCaptionContainer"] p {{ color: {MUTED}; font-size: 0.8rem; }}
[data-testid="stWidgetLabel"] p {{ color: {MUTED}; font-size: 0.78rem; }}

/* Panels: bordered containers whose key starts with "panel" (Streamlit sizes tables to fit inside its own border) */
[data-testid="stVerticalBlockBorderWrapper"]:has(> div > [class*="st-key-panel"]) {{ background: {PANEL}; border-color: {LINE}; border-radius: 8px; padding: 0.85rem 1rem; }}

/* Top bar */
.st-key-topbar {{ border-bottom: 1px solid {LINE}; padding-bottom: 0.65rem; margin-bottom: 0.15rem; }}
.st-key-topbar [data-testid="stHorizontalBlock"] {{ align-items: center; }}
.brand {{ font-size: 1.15rem; font-weight: 700; color: {TEXT}; white-space: nowrap; }}
.brand small {{ font-size: 0.68rem; font-weight: 600; color: {WARN}; border: 1px solid {WARN}; border-radius: 4px; padding: 1px 5px; margin-left: 6px; vertical-align: 2px; }}
.acct {{ text-align: right; font-size: 0.78rem; color: {MUTED}; white-space: nowrap; }}
.acct b {{ display: block; color: {TEXT}; font-size: 1.02rem; font-variant-numeric: tabular-nums; }}

/* Navigation and segmented controls read as text tabs, not a row of boxes */
[data-testid="stButtonGroup"] button {{ border: 0 !important; border-radius: 6px !important; background: transparent; color: {MUTED}; padding: 0.3rem 0.7rem; min-height: 2rem; }}
[data-testid="stButtonGroup"] button:hover {{ color: {TEXT}; background: {RAISED}; }}
[data-testid="stButtonGroup"] button[kind$="Active"] {{ background: {LINE} !important; color: {TEXT} !important; }}
[data-testid="stButtonGroup"] button[kind$="Active"] p {{ font-weight: 600; }}
.stTabs [data-baseweb="tab-list"] {{ gap: 1.4rem; border-bottom: 1px solid {LINE}; }}
.stTabs [data-baseweb="tab"] {{ padding: 0 0 0.35rem; height: 2.1rem; background: transparent; color: {MUTED}; }}
.stTabs [aria-selected="true"] {{ color: {TEXT}; }}

/* Buttons */
.stButton button, .stDownloadButton button, .stPopover button {{ border-radius: 6px; border-color: {LINE}; background: {RAISED}; min-height: 2.2rem; }}
.stButton button[kind="primary"], .stFormSubmitButton button[kind^="primary"] {{ background: {ACCENT}; border-color: {ACCENT}; color: #06101F; }}
.stButton button[kind="primary"] p, .stFormSubmitButton button[kind^="primary"] p {{ font-weight: 700; }}
.stButton button p, .stDownloadButton button p, .stPopover button p {{ font-size: 0.88rem; }}
.st-key-submit_buy button {{ background: {UP} !important; border-color: {UP} !important; color: #04150F !important; }}
.st-key-submit_sell button {{ background: {DOWN} !important; border-color: {DOWN} !important; color: #1B0507 !important; }}
.st-key-submit_buy button:disabled, .st-key-submit_sell button:disabled {{ opacity: 0.45; }}
.st-key-pct button {{ min-height: 1.75rem; padding: 0; color: {MUTED}; }}
.st-key-pct button p {{ font-size: 0.78rem; }}

/* HTML blocks */
.up {{ color: {UP}; }} .down {{ color: {DOWN}; }} .muted {{ color: {MUTED}; }}
.num {{ font-variant-numeric: tabular-nums; }}
.strip {{ display: flex; flex-wrap: wrap; gap: 0.5rem 1.9rem; align-items: flex-end; }}
.stat span {{ display: block; color: {MUTED}; font-size: 0.74rem; margin-bottom: 1px; }}
.stat b {{ font-weight: 600; font-size: 0.94rem; font-variant-numeric: tabular-nums; }}
.stat.big b {{ font-size: 1.6rem; line-height: 1.15; }}
.row {{ display: flex; justify-content: space-between; gap: 0.75rem; padding: 0.3rem 0; font-size: 0.86rem; }}
.row + .row {{ border-top: 1px solid {LINE}; }}
.row b {{ font-weight: 600; }}
.tag {{ display: inline-block; font-size: 0.72rem; color: {MUTED}; background: {RAISED}; border: 1px solid {LINE}; border-radius: 4px; padding: 1px 6px; margin: 0 4px 4px 0; }}
.avatar {{ width: 38px; height: 38px; border-radius: 50%; display: flex; align-items: center; justify-content: center; font-weight: 700; font-size: 0.85rem; background: {LINE}; color: {TEXT}; flex: none; }}
.note {{ color: {MUTED}; font-size: 0.8rem; line-height: 1.45; }}
.foot {{ color: {MUTED}; font-size: 0.75rem; border-top: 1px solid {LINE}; padding-top: 0.7rem; margin-top: 0.6rem; }}
</style>
"""


# ---------- number formats ----------
def money(v, dp=None):
    if v is None:
        return "–"
    dp = (4 if 0 < abs(v) < 1 else 2) if dp is None else dp
    return f"{'-' if v < 0 else ''}${abs(v):,.{dp}f}"


def signed_money(v):
    return ("+" if v > 0 else "") + money(v, 2)


def pct(v, dp=2):
    return "–" if v is None else f"{v:+.{dp}f}%"


def compact(v, prefix=""):
    if not v:
        return "–"
    for size, unit in ((1e12, "T"), (1e9, "B"), (1e6, "M"), (1e3, "K")):
        if abs(v) >= size:
            return f"{prefix}{v / size:.2f}{unit}"
    return f"{prefix}{v:,.0f}"


def tone(v):
    return "up" if v > 0 else "down" if v < 0 else "muted"


# ---------- HTML blocks ----------
def stat(label, value, cls="", big=False):
    return f'<div class="stat{" big" if big else ""}"><span>{escape(label)}</span><b class="{cls}">{escape(str(value))}</b></div>'


def strip(*stats):
    st.html(f'<div class="strip">{"".join(stats)}</div>')


def rows(items):
    """items: (label, value, css class)"""
    st.html("".join(
        f'<div class="row"><span class="muted">{escape(a)}</span><b class="num {c}">{escape(str(b))}</b></div>'
        for a, b, c in items))


def spark(values, width=120, height=34):
    values = [v for v in values if v == v]
    if len(values) < 2:
        return ""
    lo, hi = min(values), max(values)
    span = (hi - lo) or 1
    pts = " ".join(f"{i * width / (len(values) - 1):.1f},{height - 2 - (v - lo) / span * (height - 4):.1f}"
                   for i, v in enumerate(values))
    colour = UP if values[-1] >= values[0] else DOWN
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" '
           f'preserveAspectRatio="none"><polyline points="{pts}" fill="none" stroke="{colour}" stroke-width="1.6" '
           f'vector-effect="non-scaling-stroke"/></svg>')
    # st.html strips inline SVG, so send it as an image
    return (f'<img alt="" style="display:block;width:100%;height:{height}px" '
            f'src="data:image/svg+xml;base64,{b64encode(svg.encode()).decode()}">')


def panel(key):
    return st.container(key=f"panel_{key}", border=True)


# ---------- charts ----------
def style(fig, height=320, legend=True):
    fig.update_layout(
        height=height, margin=dict(l=4, r=4, t=26 if legend else 8, b=4),
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        font=dict(color=MUTED, size=12), hovermode="x unified", showlegend=legend,
        hoverlabel=dict(bgcolor=RAISED, bordercolor=LINE, font=dict(color=TEXT)),
        legend=dict(orientation="h", y=1.0, yanchor="bottom", x=0, font=dict(color=MUTED)),
        xaxis_rangeslider_visible=False, dragmode="pan",
    )
    fig.update_xaxes(gridcolor=LINE, zeroline=False, showgrid=False, linecolor=LINE, automargin=True,
                     showspikes=True, spikemode="across", spikecolor=MUTED, spikethickness=1, spikedash="dot")
    fig.update_yaxes(gridcolor=LINE, zeroline=False, side="right", automargin=True)
    return fig


def bar_labels(index, daily):
    """One label per bar. Plotting against labels leaves no gaps for nights, weekends or holidays."""
    return index.strftime("%d %b %Y" if daily else "%d %b %H:%M").tolist()


def label_axis(fig, index, daily, count=7):
    """Show a few readable ticks on an axis plotted with bar_labels()."""
    labels = bar_labels(index, daily)
    days = index.normalize()
    if daily:
        at, short = range(0, len(index), max(len(index) // count, 1)), "%d %b" if (index[-1] - index[0]).days < 300 else "%b %Y"
    elif days.nunique() > 1:
        starts = [i for i in range(len(index)) if i == 0 or days[i] != days[i - 1]]
        at, short = starts[::max(len(starts) // count, 1)], "%d %b"
    else:
        hours = [i for i in range(len(index)) if index[i].minute == 0]
        at, short = hours[::max(len(hours) // count, 1)], "%H:%M"
    fig.update_xaxes(type="category", tickmode="array", tickvals=[labels[i] for i in at],
                     ticktext=[index[i].strftime(short) for i in at], tickangle=0)


def candles(data, labels, name):
    return go.Candlestick(x=labels, open=data["Open"], high=data["High"], low=data["Low"], close=data["Close"],
                          name=name, showlegend=False, yhoverformat=",.2f",
                          increasing=dict(line=dict(color=UP, width=1), fillcolor=UP),
                          decreasing=dict(line=dict(color=DOWN, width=1), fillcolor=DOWN))


def show(fig, key):
    st.plotly_chart(fig, use_container_width=True, key=key, theme=None,
                    config={"displayModeBar": False, "scrollZoom": False})


def line_chart(series, height=300, suffix=""):
    """series: {name: pandas Series}. Colour follows position, so keep the order stable."""
    fig = go.Figure()
    for i, (name, s) in enumerate(series.items()):
        fig.add_scatter(x=s.index, y=s.values, name=name, mode="lines",
                        line=dict(color=SERIES[i], width=2), hovertemplate=f"%{{y:,.2f}}{suffix}")
    return style(fig, height, legend=len(series) > 1)
