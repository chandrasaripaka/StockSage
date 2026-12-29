"""Forex and crypto pair backtests on the Strategies screen."""
from concurrent.futures import ThreadPoolExecutor

import pandas as pd
import plotly.graph_objects as go_
import streamlit as st
from streamlit.runtime.scriptrunner import add_script_run_ctx, get_script_run_ctx

from .. import market
from .. import pairs as fx
from ..nav import tabs
from ..theme import ACCENT, DOWN, MUTED, TEXT, UP, WARN, candles, line_chart, panel, pct, show, stat, strip, style, tone

SMALL = 30  # fewer trades than this say very little


def load(chosen, period, interval):
    """Bars for several pairs, a few at a time. Pairs without data come back empty."""
    context = get_script_run_ctx()

    def one(pair):
        add_script_run_ctx(ctx=context)
        return market.bars(pair.symbol, period, interval)

    with ThreadPoolExecutor(max_workers=3) as pool:
        return dict(zip((p.label for p in chosen), pool.map(one, chosen)))


def amount(value, pair, signed=True):
    """A distance in pips, or in percent for crypto."""
    if value is None:
        return "–"
    sign = "+" if signed else ""
    return f"{value:{sign}.3f}%" if pair.crypto else f"{value:{sign}.1f} pips"


def rate(value):
    return "–" if value is None else f"{value:.0%}"


def setup(group, prefix):
    """The settings panel. Returns (strategy, pair, bar choice, settings for the backtest, setup params)."""
    st.markdown("### Backtest a setup")
    name = st.selectbox("Strategy", list(fx.STRATEGIES), key=f"{prefix}_strategy")
    st.caption(fx.ABOUT[name])
    labels = [p.label for p in group]
    pair = group[labels.index(st.selectbox("Pair", labels, key=f"{prefix}_pair"))]
    bars = st.selectbox("Bars", list(fx.BARS), key=f"{prefix}_bars", help="5 min covers 1 month, 15 min 60 days, 1 hour 2 years.")
    session = st.selectbox("Enter trades during", fx.SESSIONS, key=f"{prefix}_session",
                           help="London and New York each mean 08:00 to 17:00 local time."
                                + ("" if pair.crypto else " No entries from 16:30 to 17:30 New York."))
    if pair.crypto:
        cost = st.number_input("Spread and fees per trade (%)", 0.0, 2.0, pair.cost, 0.01, format="%.2f",
                               key=f"cost_{pair.symbol}",
                               help="Assumed cost of one round trip. Exchange fees differ a lot: a 0.1% fee on each "
                                    "side is 0.2% before any spread.")
    else:
        cost = st.number_input("Spread (pips)", 0.0, 20.0, pair.cost, 0.1, format="%.1f", key=f"cost_{pair.symbol}",
                               help="An assumed typical spread, charged once per trade. Check your broker's.")
    params = {}
    with st.expander("Advanced settings"):
        one, two = st.columns(2)
        settings = dict(
            cost=cost, session=session,
            risk_pct=one.number_input("Risk per trade (%)", 0.1, 5.0, 0.5, 0.1, key=f"{prefix}_risk",
                                      help="Share of the account lost if the stop is hit."),
            stop_atr=two.number_input("Stop (x range)", 0.5, 10.0, 1.5, 0.1, key=f"{prefix}_stop",
                                      help="Stop distance in average true ranges (ATR) of the last 14 bars."),
            target_multiple=one.number_input("Target (x stop)", 0.3, 10.0, 1.5, 0.1, key=f"{prefix}_target"),
            max_bars=two.number_input("Close after (bars)", 1, 500, 24, key=f"{prefix}_hold"),
            slippage=one.number_input(f"Slippage ({pair.unit})", 0.0, 5.0, 0.0, 0.01 if pair.crypto else 0.1,
                                      key=f"{prefix}_slip", help="Extra cost per trade on top of the spread."),
            max_leverage=two.number_input("Max size (x)", 1.0, 100.0, 30.0, 1.0, key=f"{prefix}_leverage",
                                          help="Largest position as a multiple of the account."))
        if name == "Trend pullback":
            params = dict(fast=one.slider("Fast average", 5, 40, 20, key=f"{prefix}_fast"),
                          slow=two.slider("Slow average", 45, 200, 50, key=f"{prefix}_slow"))
        elif name == "Range fade":
            params = dict(window=one.slider("Band length", 10, 50, 20, key=f"{prefix}_window"),
                          width=two.slider("Band width", 1.0, 3.5, 2.0, 0.1, key=f"{prefix}_width",
                                           help="In standard deviations."),
                          extreme=one.slider("RSI extreme", 10, 45, 30, key=f"{prefix}_rsi"),
                          trend_limit=two.slider("Trend limit", 0.2, 5.0, 1.0, 0.1, key=f"{prefix}_trend",
                                                 help="Trade only while the two averages are closer than this many average ranges."))
    return name, pair, bars, settings, params


def headline(figures, gross_return, pair, halves):
    strip(stat("Return after costs", pct(figures["net_return"]), tone(figures["net_return"]), big=True),
          stat("Trades", figures["trades"], big=True),
          stat("Winning trades", rate(figures["win_rate"]), big=True),
          stat("Needed to break even", rate(figures["break_even"]), big=True),
          stat("Profit factor", "–" if figures["profit_factor"] is None else f"{figures['profit_factor']:.2f}", big=True),
          stat("Worst drop", f"{figures['drawdown']:.1f}%", big=True),
          stat("Average hold", "–" if figures["avg_hold"] is None else duration(figures["avg_hold"]), big=True))
    if not figures["trades"]:
        return

    def coloured(value, shown):
        return f'<b class="{tone(value)}">{shown}</b>'

    lines = [("Before costs", f'{coloured(figures["avg_gross"], amount(figures["avg_gross"], pair))} a trade, '
                              f'{coloured(gross_return, pct(gross_return))} on the account'),
             ("After costs", f'{coloured(figures["avg_net"], amount(figures["avg_net"], pair))} a trade, '
                             f'{coloured(figures["net_return"], pct(figures["net_return"]))} on the account. Cost was '
                             f'{amount(figures["avg_cost"], pair, signed=False)} a trade, ${figures["total_cost"]:,.0f} in all'),
             ("Each half", ", then ".join(f'{coloured(part["net_return"], pct(part["net_return"]))} from {part["trades"]} trades'
                                          for _, part in halves))]
    st.html('<div class="num" style="font-size:0.86rem;line-height:1.7">'
            + "".join(f'<div><span class="muted" style="display:inline-block;width:7rem">{label}</span>{line}</div>'
                      for label, line in lines) + "</div>")


def time_axis(index):
    """One distinct label per bar. Two years of bars repeat day and time, which would fold the chart over itself."""
    labels = pd.Series(index.strftime("%d %b %Y %H:%M"))
    repeat = labels.groupby(labels).cumcount()  # crypto repeats an hour when New York clocks go back
    return labels.where(repeat == 0, labels + " (again)").tolist()


def set_ticks(fig, index, labels, form, count=6):
    at = list(range(0, len(index), max(len(index) // count, 1)))
    fig.update_xaxes(type="category", tickmode="array", tickvals=[labels[i] for i in at],
                     ticktext=[index[i].strftime(form) for i in at], tickangle=0)


def duration(minutes):
    return f"{minutes:.0f} min" if minutes < 120 else f"{minutes / 60:.1f} hours"


def trade_chart(data, trades, pair, key):
    def describe(i):
        t = trades.iloc[i]
        return f"{i + 1}. {t['entry_time']:%d %b %H:%M}  {t['side']}  {amount(t['net'], pair)}  ({t['reason'].lower()})"

    choice = st.selectbox("Trade", range(len(trades) - 1, -1, -1), format_func=describe, key=key, label_visibility="collapsed")
    trade = trades.iloc[choice]
    entry, leave = int(trade["entry_i"]), int(trade["exit_i"])
    start = max(entry - max((120 - (leave - entry)) // 2, 30), 0)
    window = data.iloc[start:max(start + 120, leave + 15)]
    x = time_axis(window.index)
    digits = f",.{pair.decimals}f"
    fig = go_.Figure(candles(window, x, pair.label))
    fig.update_traces(yhoverformat=digits)
    ends = [x[entry - start], x[min(max(leave + 1, entry + 10) - start, len(x) - 1)]]
    for label, price, colour in (("Entry", trade["entry"], TEXT), ("Stop", trade["stop"], DOWN), ("Target", trade["target"], UP)):
        fig.add_scatter(x=ends, y=[price, price], mode="lines", name=f"{label} {price:{digits}}", hoverinfo="skip",
                        line=dict(color=colour, width=1.5, dash="solid" if label == "Entry" else "dash"))
    fig.add_scatter(x=[x[entry - start]], y=[trade["entry"]], mode="markers", name="Entered", hoverinfo="skip",
                    marker=dict(symbol="triangle-up" if trade["side"] == "Long" else "triangle-down", size=13, color=ACCENT))
    fig.add_scatter(x=[x[leave - start]], y=[trade["exit"]], mode="markers", name=f"Exit {trade['exit']:{digits}}",
                    hoverinfo="skip", marker=dict(symbol="x", size=11, color=WARN))
    style(fig, 360)
    set_ticks(fig, window.index, x, "%d %b %H:%M")
    fig.update_yaxes(tickformat=digits)
    show(fig, f"{key}_chart")


def trade_list(trades, pair):
    places = f"%.{pair.decimals}f"
    frame = pd.DataFrame({
        "Side": trades["side"], "Entered": trades["entry_time"], "Entry": trades["entry"], "Exited": trades["exit_time"],
        "Exit": trades["exit"], "Closed by": trades["reason"], "Gross": trades["gross"], "Cost": trades["cost"],
        "Net": trades["net"], "R": trades["r"], "Size": trades["leverage"], "P&L": trades["pnl"]})
    number = st.column_config.NumberColumn
    when = st.column_config.DatetimeColumn(format="D MMM, HH:mm")
    moved = "%+.3f" if pair.crypto else "%+.1f"
    st.dataframe(frame, hide_index=True, use_container_width=True, height=min(35 * (len(frame) + 1) + 3, 395),
                 column_config={
                     "Entered": when, "Exited": when, "Entry": number(format=places), "Exit": number(format=places),
                     "Gross": number(format=moved), "Net": number(format=moved),
                     "Cost": number(format="%.3f" if pair.crypto else "%.1f"),
                     "R": number(format="%+.2f"), "Size": number(format="%.1fx"), "P&L": number(format="dollar")})
    st.caption(f"Gross, cost and net are in {'percent' if pair.crypto else 'pips'}. R is the net result as a multiple "
               "of the amount risked. Size is the position against the account.")


def compare_rows(group, frames, name, chosen, settings, params, bar_minutes):
    """The same settings on every pair. Each keeps its own assumed cost, except the one being edited."""
    out = []
    for pair in group:
        data = frames[pair.label]
        if len(data) < 100:
            continue
        own = dict(settings, cost=settings["cost"] if pair.label == chosen.label else pair.cost)
        equity, trades = fx.run(data, name, pair, params, bar_minutes=bar_minutes, **own)
        figures = fx.summarise(equity, trades, bar_minutes)
        out.append({"pair": pair, "cost": own["cost"], "coarse": fx.is_coarse(data, pair), **figures})
    return out


def compare(group, name, chosen, bars, settings, params):
    period, interval, minutes = fx.BARS[bars]
    with st.spinner("Loading all pairs"):
        frames = load(group, period, interval)
    results = compare_rows(group, frames, name, chosen, settings, params, minutes)
    if not results:
        st.warning("No price data for these pairs. Check your connection and try again.")
        return
    unit = chosen.unit
    frame = pd.DataFrame([{
        "Pair": r["pair"].label, "Trades": r["trades"], "Winning": None if r["win_rate"] is None else r["win_rate"] * 100,
        f"Assumed cost ({unit})": r["cost"], f"Average before costs ({unit})": r["avg_gross"],
        f"Average cost ({unit})": r["avg_cost"], f"Average after costs ({unit})": r["avg_net"],
        "Return after costs": r["net_return"], "Reliability": "Coarse prices" if r["coarse"] else "Few trades" if r["trades"] < SMALL else "Usable"}
        for r in results])
    number = st.column_config.NumberColumn
    moved = "%+.3f" if chosen.crypto else "%+.2f"
    coloured = [f"Average before costs ({unit})", f"Average after costs ({unit})", "Return after costs"]
    styled = frame.style.map(lambda v: f"color: {UP if v > 0 else DOWN if v < 0 else MUTED}", subset=coloured)
    st.dataframe(styled, hide_index=True, use_container_width=True, height=35 * (len(frame) + 1) + 3, column_config={
        "Winning": number(format="%.0f%%"), f"Assumed cost ({unit})": number(format="%.2f"),
        f"Average before costs ({unit})": number(format=moved), f"Average after costs ({unit})": number(format=moved),
        f"Average cost ({unit})": number(format="%.3f" if chosen.crypto else "%.2f"),
        "Return after costs": number(format="%+.2f%%")})
    missing = [p.label for p in group if p.label not in {r["pair"].label for r in results}]
    st.caption(f"{name}, {bars} bars, same settings for every pair. {chosen.label} uses your cost; "
               "the others use their own assumed cost." + (f" No data for {', '.join(missing)}." if missing else ""))


def results(group, prefix, name, pair, bars, settings, params):
    period, interval, minutes = fx.BARS[bars]
    data = market.bars(pair.symbol, period, interval)
    if len(data) < 100:
        st.warning(f"No price data for {pair.label}. Check your connection and try again shortly.")
        return
    signals = fx.STRATEGIES[name](data, **params)
    equity, trades = fx.backtest(data, signals, pair, bar_minutes=minutes, **settings)
    free, _ = fx.backtest(data, signals, pair, bar_minutes=minutes, **{**settings, "cost": 0.0, "slippage": 0.0})
    figures = fx.summarise(equity, trades, minutes)
    st.caption(f"{pair.label}, {bars} bars, {data.index[0]:%d %b %Y} to {data.index[-1]:%d %b %Y}")
    headline(figures, (free.iloc[-1] / 10_000 - 1) * 100, pair, fx.halves(equity, trades))
    if fx.is_coarse(data, pair):
        st.warning(f"Yahoo's {pair.label} prices move in steps of about {amount(fx.price_step(data, pair), pair, signed=False)}, "
                   "too coarse for this bar size. Treat this result as noise, or choose longer bars or another pair.")
    if trades.empty and name == "London open breakout" and settings["session"] == "New York":
        st.info("No trades. This setup enters between 08:00 and 11:00 London, before New York opens. Choose another session.")
    elif trades.empty:
        st.info("No trades with these settings. Try another session, strategy or bar size.")
    elif len(trades) < SMALL:
        st.warning(f"Only {len(trades)} trades. That is too small a sample to judge this setup.")
    view = tabs("Result", ["Account value", "Trades on chart", "Trade list", "Compare pairs"], f"{prefix}_view")
    if view == "Compare pairs":
        compare(group, name, pair, bars, settings, params)
    elif view == "Account value":
        x = time_axis(data.index)
        fig = line_chart({"After costs": equity.set_axis(x), "Before costs": free.set_axis(x)}, 360)
        fig.update_yaxes(tickprefix="$")
        set_ticks(fig, data.index, x, "%b %Y" if bars == "1 hour" else "%d %b")
        show(fig, f"{prefix}_equity")
    elif trades.empty:
        st.caption("There are no trades to show.")
    elif view == "Trades on chart":
        trade_chart(data, trades, pair, f"{prefix}_trade_{pair.symbol}_{name}_{bars}")
    else:
        trade_list(trades, pair)
    st.caption("Starts with $10,000. Enters at the next bar's open. If a bar touches both stop and target, the stop counts. "
               + ("" if pair.crypto else "Positions close before the weekend. Overnight interest is not counted. Yahoo's forex highs "
                                        "and lows are rough, so stop and target fills are approximate. ")
               + "New York time. Past results do not predict future ones.")


def render(group, prefix):
    left, right = st.columns([1, 3])
    with left, panel(f"{prefix}_setup"):
        name, pair, bars, settings, params = setup(group, prefix)
    with right, panel(f"{prefix}_result"):
        results(group, prefix, name, pair, bars, settings, params)
