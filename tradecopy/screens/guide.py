"""Scalping guide: the idea, the three setups on real bars, costs, best hours and risks."""
import pandas as pd
import plotly.graph_objects as go_
import streamlit as st

from .. import market
from .. import pairs as fx
from ..nav import tabs
from ..theme import ACCENT, DOWN, TEXT, UP, WARN, bar_labels, candles, panel, show, stat, strip, style
from .pairs import amount, load

EVERY = fx.FOREX + fx.CRYPTO
RULES = {
    "Trend pullback": [("Trend", "20 bar average above the 50 for buys, below for sells"),
                       ("Enter", "Price touches the 20, then closes back beyond it")],
    "Range fade": [("Trend", "Weak: the two averages are less than one average range apart"),
                   ("Enter", "Close outside the band with RSI under 30 (buy) or over 70 (sell)")],
    "London open breakout": [("Range", "High and low from 00:00 to 08:00 London"),
                             ("Enter", "First close outside it before 11:00, once a day")],
}


def text(*paragraphs):
    st.html("".join(f'<p style="margin:0 0 0.45rem;font-size:0.86rem;line-height:1.5">{p}</p>' for p in paragraphs))


def example(name, pair, data):
    """The latest trade this setup took, drawn from real bars, whether it won or lost."""
    signals = fx.STRATEGIES[name](data)
    _, trades = fx.backtest(data, signals, pair)
    done = trades[trades["reason"] != "End of data"]
    if done.empty:
        st.caption("No example in the last month of data.")
        return
    trade = done.iloc[-1]
    entry, leave = int(trade["entry_i"]), int(trade["exit_i"])
    start = max(entry - 30, 0)
    window = data.iloc[start:max(leave + 6, start + 48)]
    x = bar_labels(window.index, daily=False)
    fig = go_.Figure(candles(window, x, pair.label))
    fig.update_traces(yhoverformat=f",.{pair.decimals}f")
    if name != "London open breakout":
        line = fx.ema(data["Close"], 20) if name == "Trend pullback" else data["Close"].rolling(20).mean()
        fig.add_scatter(x=x, y=line.iloc[start:start + len(x)], mode="lines", line=dict(color=ACCENT, width=1.5),
                        hoverinfo="skip")
    ends = [x[entry - start], x[min(leave - start + 1, len(x) - 1)]]
    for price, colour in ((trade["stop"], DOWN), (trade["target"], UP)):
        fig.add_scatter(x=ends, y=[price, price], mode="lines", hoverinfo="skip", line=dict(color=colour, width=1.5, dash="dash"))
    fig.add_scatter(x=[x[entry - start]], y=[trade["entry"]], mode="markers", hoverinfo="skip",
                    marker=dict(symbol="triangle-up" if trade["side"] == "Long" else "triangle-down", size=12, color=TEXT))
    fig.add_scatter(x=[x[leave - start]], y=[trade["exit"]], mode="markers", hoverinfo="skip",
                    marker=dict(symbol="x", size=10, color=WARN))
    style(fig, 210, legend=False)
    ticks = [2, len(window) // 2]
    fig.update_xaxes(type="category", tickmode="array", tickvals=[x[i] for i in ticks], tickangle=0,
                     ticktext=[window.index[i].strftime("%H:%M") for i in ticks])
    fig.update_yaxes(tickformat=f",.{pair.decimals - 1}f", nticks=5)
    show(fig, f"example_{name}")
    st.caption(f"Latest example: {pair.label}, {trade['entry_time']:%d %b %Y %H:%M} New York. {trade['side']}, "
               f"closed by {trade['reason'].lower()}, {amount(trade['net'], pair)} after a {pair.cost:g} pip spread.")


def basics():
    with panel("guide_what"):
        st.markdown("### What scalping is")
        text("Scalping means taking many small trades that last minutes, each aiming at a few pips. A pip is 0.0001 of most "
             "currency prices, and 0.01 for yen pairs.",
             "Because each target is small, the spread (the gap between the buying and selling price) takes a large share "
             "of every trade. A setup has to earn more than that before it makes anything.")
    pair = fx.FOREX[0]
    data = market.bars(pair.symbol, *fx.BARS["5 min"][:2])
    for column, name in zip(st.columns(3), fx.STRATEGIES):
        with column, panel(f"guide_{name.split()[0].lower()}"):
            st.markdown(f"### {name}")
            st.html("".join(f'<div class="row" style="justify-content:flex-start;min-height:3.1rem">'
                            f'<span class="muted" style="width:3rem;flex:none">{a}</span><span>{b}</span></div>'
                            for a, b in RULES[name]))
            if len(data) < 100:
                st.warning("No price data for the example. Check your connection and try again.")
            else:
                example(name, pair, data)
    st.caption("All three enter at the next bar's open and exit the same way: a stop 1.5 average bar ranges away, a target 1.5 times that distance, or after "
               "24 bars. Dashed red is the stop, dashed green the target, the triangle the entry and the cross the exit. "
               "The blue line is the 20 bar average. These examples show how the rules work, not how often they win.")


def costs():
    left, right = st.columns([1, 1.5])
    with left, panel("guide_calculator"):
        st.markdown("### Cost calculator")
        a, b, c = st.columns(3)
        target = a.number_input("Target (pips)", 0.5, 500.0, 5.0, 0.5, key="calc_target")
        stop = b.number_input("Stop (pips)", 0.5, 500.0, 5.0, 0.5, key="calc_stop")
        spread = c.number_input("Spread (pips)", 0.0, 50.0, 1.0, 0.1, key="calc_spread")
        need, free = fx.break_even(target, stop, spread), fx.break_even(target, stop, 0)
        strip(stat("Win rate needed", f"{need:.0%}" if need <= 1 else "Not possible", "down" if need > 1 else "", big=True),
              stat("Without the spread", f"{free:.0%}", big=True),
              stat("A win pays", f"{target - spread:+.1f} pips", big=True),
              stat("A loss costs", f"{-(stop + spread):+.1f} pips", big=True))
        st.caption("Win rate needed = (stop + spread) / (target + stop). It leaves out slippage, which makes it higher.")
        if need > 1:
            st.warning("The spread is bigger than the target, so even winning every trade loses money.")
    with right, panel("guide_ranges"):
        st.markdown("### How far each pair moves against what it costs")
        frames = load(EVERY, *fx.BARS["5 min"][:2])
        table = []
        for pair in EVERY:
            data = frames[pair.label]
            typical = fx.median_range(data, pair) if len(data) else None
            share = pair.cost / typical * 100 if typical else None
            table.append({"Pair": pair.label, "Typical 5 min range": amount(typical, pair, signed=False),
                          "Assumed cost": f"{pair.cost:.2f}%" if pair.crypto else f"{pair.cost:.1f} pips",
                          "Cost as share of range": share,
                          "Price data": None if not len(data) else "Too coarse" if fx.is_coarse(data, pair) else "Usable"})
        if not any(len(f) for f in frames.values()):
            st.warning("No price data. Check your connection and try again.")
            return
        st.dataframe(pd.DataFrame(table), hide_index=True, use_container_width=True, height=35 * (len(table) + 1) + 3,
                     column_config={"Cost as share of range": st.column_config.NumberColumn(format="%.0f%%")})
        first = min(f.index[0] for f in frames.values() if len(f))
        last = max(f.index[-1] for f in frames.values() if len(f))
        st.caption(f"Median high to low of one 5 minute bar, {first:%d %b} to {last:%d %b %Y}. Costs are assumptions: "
                   "check what your broker or exchange charges. Lower share is better. "
                   "Too coarse means Yahoo rounds the price so much that short bars are mostly noise.")


def hours_and_risks():
    left, right = st.columns([1.7, 1])
    with left, panel("guide_hours"):
        a, b = st.columns([2.4, 1], vertical_alignment="center")
        a.markdown("### When each pair moves most")
        labels = [p.label for p in EVERY]
        pair = EVERY[labels.index(b.selectbox("Pair", labels, key="guide_pair", label_visibility="collapsed"))]
        data = market.bars(pair.symbol, *fx.BARS["5 min"][:2])
        if len(data) < 100:
            st.warning(f"No price data for {pair.label}. Check your connection and try again shortly.")
        else:
            if fx.is_coarse(data, pair):
                st.warning(f"Yahoo's {pair.label} prices are too coarse for 5 minute bars, so this chart mostly shows rounding.")
            hourly = fx.range_by_hour(data, pair)
            fig = go_.Figure(go_.Bar(x=[f"{h:02d}" for h in hourly.index], y=hourly.values,
                                     marker=dict(color=ACCENT, cornerradius=3),
                                     hovertemplate="%{x}:00: %{y:." + ("3f}%" if pair.crypto else "1f} pips") + "<extra></extra>"))
            style(fig, 340, legend=False).update_layout(hovermode="closest", bargap=0.3)
            fig.update_xaxes(type="category", tickangle=0, title_text="Hour of day, New York time")
            fig.update_yaxes(ticksuffix="%" if pair.crypto else "")
            show(fig, "guide_hourly")
            st.caption(f"Median 5 minute range in {'percent' if pair.crypto else 'pips'} for each hour, "
                       f"{data.index[0]:%d %b} to {data.index[-1]:%d %b %Y}. A wider range leaves more room over the cost."
                       + ("" if pair.crypto else " Around 17:00 spreads are usually far wider, so the backtests do not enter then."))
    with right, panel("guide_risks"):
        st.markdown("### Main risks")
        text("<b>Leverage.</b> Stops this close allow very large positions. A price jump past the stop then loses far more "
             "than planned.",
             "<b>News.</b> Rate decisions and jobs reports move prices in seconds, and spreads widen at the same time.",
             "<b>Slippage.</b> Your fill can be worse than the price you saw. On a few pip target that matters.",
             "<b>Overtrading.</b> Every extra trade pays the spread again.")
        st.markdown("### Limits of this data")
        text("Prices come from Yahoo Finance, not from a broker. Many forex bars are flat snapshots, so 1 minute bars are "
             "not offered.",
             "There is no usable volume and the quoted bid and ask are unreliable, so spreads here are assumptions.",
             "EUR/USD and AUD/USD prices are rounded to steps of about 1.2 and 0.4 pips, too coarse for 5 minute scalping.",
             "Highs and lows vary in quality. EUR/USD, GBP/USD and AUD/USD bars often show nothing beyond the open and "
             "close, while USD/CAD lows can sit pips under the price. Stop and target fills are only approximate.",
             "A backtest cannot see the order of prices inside a bar, and leaves out overnight interest.")


def render():
    view = tabs("Guide", ["The setups", "Costs and pairs", "Best hours and risks"], "guide_view")
    {"The setups": basics, "Costs and pairs": costs, "Best hours and risks": hours_and_risks}[view]()
