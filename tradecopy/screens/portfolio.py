import pandas as pd
import plotly.graph_objects as go_
import streamlit as st

from quotes import fetch_quote_with_profile

from .. import account, market
from ..nav import go, symbol_table, tabs
from ..theme import (ACCENT, LINE, MUTED, SERIES, TEXT, line_chart, money, panel, pct, show, signed_money, stat,
                     strip, style, tone)
from .trade import HOLDING_COLUMNS, ORDER_COLUMNS

C = st.column_config


def allocation_bar(s):
    parts = [("Cash", s["cash"], "#5B6675"), ("Your positions", s["invested"], SERIES[0]),
             ("Copied portfolios", s["copied"], SERIES[1])]
    parts = [(n, v / s["equity"] * 100, c) for n, v, c in parts if v > 0.005]
    bar = "".join(f'<div style="width:{w:.2f}%;background:{c}" title="{n}: {w:.1f}%"></div>' for n, w, c in parts)
    key = "".join(f'<span style="margin-right:18px"><i style="display:inline-block;width:9px;height:9px;'
                  f'border-radius:2px;background:{c};margin-right:6px"></i>{n} <b style="color:{TEXT}">{w:.1f}%</b></span>'
                  for n, w, c in parts)
    st.html(f'<div style="display:flex;gap:2px;height:10px;border-radius:4px;overflow:hidden;margin:12px 0 8px">{bar}'
            f'</div><div class="note">{key}</div>')


def empty():
    st.info("You don't have any positions yet. Buy a stock or copy a portfolio to see it here.")
    a, b, _ = st.columns([1, 1.2, 4])
    a.button("Go to Trade", on_click=go, args=("Trade",), type="primary", use_container_width=True)
    b.button("Browse portfolios to copy", on_click=go, args=("Copy trading",), use_container_width=True)


def holdings(s):
    if not s["holdings"]:
        return empty()
    frame = pd.DataFrame(s["holdings"])
    frame["Weight"] = frame["Value"] / s["equity"] * 100
    symbol_table(frame.sort_values("Value", ascending=False), "holdings", HOLDING_COLUMNS, colour=("P&L", "P&L %"))
    st.caption("Select a row to buy more or sell. Weight is the share of your total account.")


def exposure(s):
    """Every stock held, whether bought directly or through a copied portfolio."""
    total = {h["Symbol"]: h["Value"] for h in s["holdings"]}
    for copy, value in s["copies"]:
        raw = {sym: q * copy["entry"][sym] for sym, q in copy["holdings"].items()}
        for sym, v in raw.items():
            total[sym] = total.get(sym, 0) + value * v / sum(raw.values())
    return pd.Series(total, dtype=float).sort_values(ascending=False)


def risk(s):
    held = exposure(s)
    if held.empty:
        return empty()
    weights = held / held.sum()
    sectors, beta, covered = {}, 0.0, 0.0
    with st.spinner("Loading company details"):
        for sym, w in weights.items():
            try:
                info = fetch_quote_with_profile(sym)
            except LookupError:
                info = {}
            sector = info.get("sector") or ("Crypto" if market.is_crypto(sym) else "Funds and other")
            sectors[sector] = sectors.get(sector, 0) + w * 100
            if info.get("beta"):
                beta, covered = beta + w * info["beta"], covered + w
    history = market.closes(list(held.index), "6mo")
    returns = history.pct_change(fill_method=None).dropna()
    pairs = returns.corr() if returns.shape[1] > 1 and len(returns) > 20 else None
    average = None
    if pairs is not None:
        n = len(pairs)
        average = (pairs.values.sum() - n) / (n * (n - 1))
    top_sector = max(sectors, key=sectors.get)

    strip(stat("Portfolio beta", f"{beta / covered:.2f}" if covered else "–", big=True),
          stat("Largest holding", f"{weights.index[0]} {weights.iloc[0]:.0%}", big=True),
          stat("Largest sector", f"{top_sector} {sectors[top_sector]:.0f}%", big=True),
          stat("Average correlation", f"{average:.2f}" if average is not None else "–", big=True))
    notes = []
    if weights.iloc[0] > 0.3:
        notes.append(f"{weights.index[0]} is {weights.iloc[0]:.0%} of what you have invested.")
    if sectors[top_sector] > 50:
        notes.append(f"{sectors[top_sector]:.0f}% is in one sector, {top_sector}.")
    if average is not None and average > 0.6:
        notes.append("Your holdings tend to move together, so they offer little protection for each other.")
    if notes:
        st.warning("Concentration: " + " ".join(notes))

    left, right = st.columns(2)
    with left:
        st.markdown("### Sector share")
        ordered = sorted(sectors.items(), key=lambda kv: kv[1])
        fig = go_.Figure(go_.Bar(x=[v for _, v in ordered], y=[k for k, _ in ordered], orientation="h",
                                 marker=dict(color=ACCENT, cornerradius=4), width=0.5, text=[f"{v:.0f}%" for _, v in ordered],
                                 textposition="outside", textfont=dict(color=TEXT), hovertemplate="%{y}: %{x:.1f}%<extra></extra>"))
        style(fig, max(170, 52 * len(ordered) + 30), legend=False).update_layout(hovermode="closest")
        fig.update_xaxes(visible=False, range=[0, max(sectors.values()) * 1.2])
        fig.update_yaxes(side="left", showgrid=False)
        show(fig, "sectors")
    with right:
        st.markdown("### Correlation of daily returns, 6 months")
        if pairs is None:
            st.caption("Hold at least two stocks to compare how they move.")
        else:
            fig = go_.Figure(go_.Heatmap(z=pairs.values, x=pairs.columns, y=pairs.index, zmin=-1, zmax=1, xgap=2, ygap=2,
                                         colorscale=[[0, "#E76624"], [0.5, LINE], [1, "#338CED"]],
                                         text=pairs.round(2).values if len(pairs) <= 8 else None, texttemplate="%{text}" if len(pairs) <= 8 else None,
                                         textfont=dict(color=TEXT), colorbar=dict(thickness=8, tickfont=dict(color=MUTED)),
                                         hovertemplate="%{y} and %{x}: %{z:.2f}<extra></extra>"))
            style(fig, 300, legend=False).update_layout(hovermode="closest")
            fig.update_yaxes(side="left", autorange="reversed")
            show(fig, "correlation")
    rebalance(s)


def apply_plan(plan):
    for side in ("Sell", "Buy"):  # sell first so the cash is there to buy with
        for p in plan:
            if p["Side"] == side:
                qty = p["Quantity"] if side == "Sell" else min(p["Quantity"], st.session_state.cash / p["Price"])
                error = account.execute(side, p["Symbol"], qty, p["Price"], "Rebalance")
                if error:
                    st.toast(f"{p['Symbol']}: {error}")
    st.toast("Rebalanced to equal weights")


def rebalance(s):
    if len(s["holdings"]) < 2:
        return
    st.markdown("### Even out your own positions")
    target = s["invested"] / len(s["holdings"])
    plan = [{"Symbol": h["Symbol"], "Side": "Sell" if h["Value"] > target else "Buy",
             "Quantity": abs(h["Value"] - target) / h["Last price"], "Price": h["Last price"],
             "Total": abs(h["Value"] - target), "Weight now": h["Value"] / s["invested"] * 100,
             "Weight after": 100 / len(s["holdings"])}
            for h in s["holdings"] if abs(h["Value"] - target) > target * 0.02]
    if not plan:
        st.caption("Your positions are already close to equal weights.")
        return
    st.dataframe(pd.DataFrame(plan), hide_index=True, use_container_width=True, column_config={
        **ORDER_COLUMNS, "Weight now": C.NumberColumn(format="%.1f%%"), "Weight after": C.NumberColumn(format="%.1f%%")})
    st.button("Place these paper trades", on_click=apply_plan, args=(plan,))


def performance(s):
    held = exposure(s)
    if held.empty:
        return empty()
    span = tabs("Period", ["3 months", "6 months", "1 year"], "perf_span")
    frame = market.closes([*held.index, market.BENCHMARK], {"3 months": "3mo", "6 months": "6mo", "1 year": "1y"}[span])
    names = [x for x in held.index if x in frame]
    window = frame[names].dropna() if names else pd.DataFrame()
    if len(window) < 3:
        st.warning("Price history is unavailable right now.")
        return
    weights = held[names] / held[names].sum()
    value = (window / window.iloc[-1] * weights).sum(axis=1)
    value = value / value.iloc[0] * 100
    stats = market.performance(value)
    series = {"Your current holdings": value}
    if market.BENCHMARK in frame:
        bench = frame[market.BENCHMARK].reindex(window.index).dropna()
        series["S&P 500 (SPY)"] = bench / bench.iloc[0] * 100
    st.caption("How the stocks you hold today would have performed at their current share counts. "
               "This is not your trading record. Both lines start at 100.")
    strip(stat("Return", pct(stats["return"]), tone(stats["return"]), big=True),
          stat("Volatility (yearly)", f"{stats['volatility']:.1f}%", big=True),
          stat("Sharpe ratio (0% risk-free)", f"{stats['sharpe']:.2f}", big=True),
          stat("Worst drop", f"{stats['drawdown']:.1f}%", big=True))
    show(line_chart(series, 340), "performance")


def orders():
    history = pd.DataFrame(st.session_state.orders)
    if history.empty:
        st.caption("No orders yet.")
        return
    a, b, c = st.columns([1, 2, 1], vertical_alignment="bottom")
    side = a.selectbox("Side", ["All", "Buy", "Sell"], key="order_side")
    symbols = b.multiselect("Symbols", sorted(history["Symbol"].unique()), key="order_symbols", placeholder="All symbols")
    view = history[(history["Side"] == side) | (side == "All")]
    view = view[view["Symbol"].isin(symbols)] if symbols else view
    c.download_button("Download CSV", view.to_csv(index=False), "tradecopy-orders.csv", "text/csv", use_container_width=True)
    st.dataframe(view, hide_index=True, use_container_width=True, column_config=ORDER_COLUMNS)


def render():
    s = account.summary()
    with panel("equity"):
        strip(stat("Total account value", money(s["equity"]), big=True),
              stat("Today", signed_money(s["today"]), tone(s["today"]), big=True),
              stat("All-time profit or loss", f"{signed_money(s['pnl'])} ({pct(s['pnl'] / account.START_CASH * 100)})",
                   tone(s["pnl"]), big=True),
              stat("Cash", money(s["cash"]), big=True), stat("Your positions", money(s["invested"]), big=True),
              stat("Copied portfolios", money(s["copied"]), big=True))
        allocation_bar(s)
    with panel("portfolio"):
        view = tabs("View", ["Holdings", "Risk", "Performance", "Orders"], "portfolio_view")
        {"Holdings": lambda: holdings(s), "Risk": lambda: risk(s), "Performance": lambda: performance(s),
         "Orders": orders}[view]()
