import plotly.graph_objects as go_
import streamlit as st

import trading_strategies as library

from .. import backtest, market
from .. import pairs as fx
from ..nav import tabs
from ..theme import DOWN, UP, bar_labels, label_axis, line_chart, panel, pct, show, stat, strip, style, tone
from . import guide, pairs

ABOUT = {
    "Moving average crossover": "Buys when the fast average rises above the slow one, and sells when it falls below.",
    "Scalping": "Buys strong upward bars on heavy volume above a short average, and sells the reverse.",
    "Volatility breakout": "Waits for a quiet spell, then buys a sharp move up and sells a sharp move down.",
}
DATA = {"5 min bars, 1 month": ("1mo", "5m"), "15 min bars, 1 month": ("1mo", "15m"),
        "1 hour bars, 6 months": ("6mo", "1h"), "Daily bars, 1 year": ("1y", "1d"), "Daily bars, 2 years": ("2y", "1d")}


def build(name, symbol):
    # strategy_id=-1 keeps the shared strategy classes from saving a database row for each test
    common = dict(name=name, symbol=symbol, timeframe="", strategy_id=-1)
    if name == "Moving average crossover":
        fast = st.slider("Fast average (bars)", 5, 50, 20)
        slow = st.slider("Slow average (bars)", 20, 200, 50)
        if fast >= slow:
            st.warning("Make the fast average shorter than the slow one.")
            return None
        return library.MovingAverageCrossover(fast_period=fast, slow_period=slow, **common)
    if name == "Scalping":
        return library.ScalpingStrategy(
            ema_period=st.slider("Average length (bars)", 5, 20, 9),
            volume_threshold=st.slider("Volume against average", 1.0, 3.0, 1.5, 0.1, format="%.1fx"),
            price_change_threshold=st.slider("Smallest bar move", 0.05, 1.0, 0.1, 0.05, format="%.2f%%"),
            momentum_lookback=st.slider("Momentum window (bars)", 3, 15, 5), **common)
    return library.VolatilityBreakoutStrategy(
        atr_period=st.slider("Range window (bars)", 5, 30, 14),
        breakout_multiple=st.slider("Breakout size", 0.1, 3.0, 0.5, 0.1, format="%.1fx range"),
        max_volatility_threshold=st.slider("Quiet if range is below", 0.1, 5.0, 2.0, 0.1, format="%.1f%%") / 100, **common)


def render():
    view = tabs("Market", ["Stocks", "Forex", "Crypto pairs", "Scalping guide"], "strat_market")
    if view == "Forex":
        pairs.render(fx.FOREX, "fx")
    elif view == "Crypto pairs":
        pairs.render(fx.CRYPTO, "cr")
    elif view == "Scalping guide":
        guide.render()
    else:
        stocks()


def stocks():
    left, right = st.columns([1, 3])
    with left, panel("setup"):
        st.markdown("### Backtest a strategy")
        name = st.selectbox("Strategy", list(ABOUT), key="bt_strategy")
        st.caption(ABOUT[name])
        symbol = st.text_input("Symbol", st.session_state.symbol, key="bt_symbol").strip().upper()
        span = st.selectbox("Price data", list(DATA), index=3, key="bt_data")
        strategy = build(name, symbol)
        cost = st.number_input("Cost per trade (%)", 0.0, 2.0, 0.05, 0.01, help="Covers fees and slippage, charged on each buy and each sell.")
    with right, panel("result"):
        if not strategy or not symbol:
            st.caption("Adjust the settings to see a result.")
            return
        data = market.bars(symbol, *DATA[span])
        if len(data) < 30:
            st.warning(f"Not enough price data for {symbol}. Check the symbol or choose another range.")
            return
        signals = strategy.analyze(data.rename(columns=str.lower))["signal"]
        equity, trades = backtest.run(data, signals, cost)
        hold = data["Close"] / data["Open"].iloc[0] * 10_000
        result, passive = (equity.iloc[-1] / 10_000 - 1) * 100, (hold.iloc[-1] / 10_000 - 1) * 100
        strip(stat("Strategy return", pct(result), tone(result), big=True), stat("Buy and hold", pct(passive), tone(passive), big=True),
              stat("Trades", len(trades), big=True),
              stat("Winning trades", f"{(trades['P&L'] > 0).mean():.0%}" if len(trades) else "–", big=True),
              stat("Worst drop", f"{(equity / equity.cummax() - 1).min() * 100:.1f}%", big=True))
        if trades.empty:
            st.info("No trades were triggered. Loosen the settings or try a longer range.")
        elif len(trades) < 20:
            st.caption(f"Only {len(trades)} trades, which is too few to judge a strategy on.")
        view = tabs("Result", ["Account value", "Trades on chart", "Trade list"], "bt_view")
        daily = DATA[span][1] == "1d"
        x = bar_labels(data.index, daily)
        if view == "Account value":
            fig = line_chart({name: equity.set_axis(x), "Buy and hold": hold.set_axis(x)}, 420)
            fig.update_yaxes(tickprefix="$")
        elif view == "Trades on chart":
            fig = go_.Figure(go_.Scatter(x=x, y=data["Close"], mode="lines", name=symbol,
                                         line=dict(color="#8D97A5", width=1.5), hovertemplate="%{y:,.2f}"))
            place = dict(zip(data.index, x))
            for col, price_col, label, colour, mark in (("Bought", "Buy price", "Buy", UP, "triangle-up"),
                                                        ("Sold", "Sell price", "Sell", DOWN, "triangle-down")):
                if len(trades):
                    fig.add_scatter(x=[place[t] for t in trades[col]], y=trades[price_col], mode="markers", name=label,
                                    marker=dict(symbol=mark, size=11, color=colour, line=dict(color="#11151C", width=2)))
            style(fig, 420)
        else:
            if len(trades):
                when = st.column_config.DatetimeColumn(format="D MMM YYYY" if daily else "D MMM, HH:mm")
                st.dataframe(trades, hide_index=True, use_container_width=True, height=min(35 * (len(trades) + 1) + 3, 420), column_config={
                    "Bought": when, "Sold": when,
                    "Buy price": st.column_config.NumberColumn(format="dollar"), "Sell price": st.column_config.NumberColumn(format="dollar"),
                    "P&L": st.column_config.NumberColumn(format="dollar"), "P&L %": st.column_config.NumberColumn(format="%+.2f%%")})
            fig = None
        if fig:
            label_axis(fig, data.index, daily)
            show(fig, "backtest")
        st.caption("Starts with $10,000. Signals are acted on at the next bar's opening price. Past results do not predict future ones.")
