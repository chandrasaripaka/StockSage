import pandas as pd
import streamlit as st
from plotly.subplots import make_subplots

from quotes import fetch_quote, fetch_quotes

from .. import account, market
from ..nav import symbol_table, tabs
from ..theme import (SERIES, bar_labels, candles, compact, label_axis, money, panel, pct, rows, show, signed_money, stat,
                     strip, style, tone)

RANGES = {"1D": ("1d", "5m"), "5D": ("5d", "15m"), "1M": ("1mo", "1h"), "6M": ("6mo", "1d"), "1Y": ("1y", "1d")}
C = st.column_config


def load_symbol():
    typed = st.session_state.trade_find.strip().upper()
    st.session_state.trade_find = ""
    if not typed:
        return
    if typed in fetch_quotes([typed]):
        st.session_state.symbol = typed
    else:
        st.toast(f"No quote found for {typed}.")


def toggle_watch(symbol):
    watch = st.session_state.watchlist
    watch.remove(symbol) if symbol in watch else watch.append(symbol)


def header(symbol, q):
    move, move_pct = market.change(q), market.change_pct(q)
    left, right = st.columns([6, 1], vertical_alignment="center")
    with left:
        stats = [stat(q.get("shortName", symbol), symbol, big=True),
                 stat("Last price", money(market.price(q)), tone(move), big=True),
                 stat("Change", f"{signed_money(move)} ({pct(move_pct)})", tone(move)),
                 stat("Day high", money(q.get("dayHigh"))), stat("Day low", money(q.get("dayLow"))),
                 stat("Volume", compact(q.get("volume"))), stat("Market cap", compact(q.get("marketCap"), "$"))]
        if q.get("bid") and q.get("ask"):
            stats.append(stat("Bid / ask", f"{q['bid']:,.2f} / {q['ask']:,.2f}"))
        strip(*stats)
    with right:
        st.button("Remove from watchlist" if symbol in st.session_state.watchlist else "Add to watchlist",
                  on_click=toggle_watch, args=(symbol,), use_container_width=True, key="watch_toggle")


def chart(symbol):
    left, right = st.columns([1, 1], vertical_alignment="center")
    with left:
        span = tabs("Range", list(RANGES), "chart_range")
    with right:
        overlays = st.pills("Overlays", ["20-bar average", "50-bar average"], selection_mode="multi",
                            default=["20-bar average"], key="overlays", label_visibility="collapsed")
    data = market.bars(symbol, *RANGES[span])
    if data.empty:
        st.warning(f"No chart data for {symbol} right now.")
        return
    fig = make_subplots(rows=2, cols=1, shared_xaxes=True, row_heights=[0.8, 0.2], vertical_spacing=0.03)
    daily = RANGES[span][1] == "1d"
    x = bar_labels(data.index, daily)
    fig.add_trace(candles(data, x, symbol), row=1, col=1)
    for n, colour in ((20, SERIES[0]), (50, SERIES[3])):
        if f"{n}-bar average" in overlays and len(data) > n:
            fig.add_scatter(x=x, y=data["Close"].rolling(n).mean(), name=f"{n}-bar average", mode="lines",
                            line=dict(color=colour, width=1.5), hovertemplate="%{y:,.2f}", row=1, col=1)
    fig.add_bar(x=x, y=data["Volume"], name="Volume", marker=dict(color="#3A4554", line_width=0),
                showlegend=False, hovertemplate="%{y:.3s}", row=2, col=1)
    style(fig, 470)
    label_axis(fig, data.index, daily)
    fig.update_yaxes(tickformat=".2s", nticks=3, row=2, col=1)
    fig.add_hline(y=data["Close"].iloc[-1], line=dict(color="#5B6675", width=1, dash="dot"), row=1, col=1)
    show(fig, "trade_chart")


def set_fraction(side, fraction, at, symbol):
    available = st.session_state.cash / at if side == "Buy" else account.held(symbol)
    # Round down so 100% never costs a cent more than the cash available
    st.session_state.ticket_qty = int(available * fraction * 1e4) / 1e4


def submit(side, symbol, kind, limit):
    qty = st.session_state.ticket_qty
    if kind == "Limit":
        error = account.place_limit(side, symbol, qty, limit)
        done = f"Limit order placed: {side.lower()} {qty:g} {symbol} at {money(limit)}"
    else:
        try:
            at = market.price(fetch_quote(symbol))
        except LookupError:
            at = 0
        error = account.execute(side, symbol, qty, at) if at else "Price unavailable. Try again shortly."
        done = f"{'Bought' if side == 'Buy' else 'Sold'} {qty:g} {symbol} at {money(at)}"
    if error:
        st.session_state.ticket_error = error
    else:
        st.session_state.ticket_error = None
        st.session_state.ticket_qty = 0.0
        st.toast(done)


def ticket(symbol, last):
    side = tabs("Side", ["Buy", "Sell"], "ticket_side")
    kind = tabs("Order type", ["Market", "Limit"], "ticket_kind")
    limit = last
    if kind == "Limit":
        limit = st.number_input("Limit price ($)", min_value=0.0001, value=float(round(last, 2)) or 0.0001,
                                step=0.01, format="%.2f" if last >= 1 else "%.4f", key=f"limit_{symbol}")
    st.session_state.setdefault("ticket_qty", 0.0)
    qty = st.number_input("Quantity", min_value=0.0, step=1.0, format="%.4f", key="ticket_qty")
    with st.container(key="pct"):
        for col, f in zip(st.columns(4, gap="small"), (0.25, 0.5, 0.75, 1.0)):
            col.button(f"{f:.0%}", key=f"frac_{f}", on_click=set_fraction, args=(side, f, limit, symbol),
                       use_container_width=True)
    rows([("Cash available", money(st.session_state.cash), ""),
          ("You hold", f"{account.held(symbol):g}", ""),
          ("Estimated total", money(qty * limit), "")])
    with st.container(key=f"submit_{side.lower()}"):
        st.button(f"{side} {symbol}", key="submit_order", on_click=submit, args=(side, symbol, kind, limit),
                  disabled=qty <= 0, use_container_width=True)
    if st.session_state.get("ticket_error"):
        st.error(st.session_state.ticket_error)
    st.caption("Paper trading only. No fees, and market orders fill at the last quoted price.")


HOLDING_COLUMNS = {
    "Quantity": C.NumberColumn(format="%.4g"), "Avg price": C.NumberColumn(format="dollar"),
    "Last price": C.NumberColumn(format="dollar"), "Value": C.NumberColumn(format="dollar"),
    "P&L": C.NumberColumn(format="dollar"), "P&L %": C.NumberColumn(format="%+.2f%%"),
    "Weight": C.ProgressColumn(format="%.0f%%", min_value=0, max_value=100),
}
ORDER_COLUMNS = {
    "Quantity": C.NumberColumn(format="%.4g"), "Price": C.NumberColumn(format="dollar"),
    "Total": C.NumberColumn(format="dollar"), "Realised P&L": C.NumberColumn(format="dollar"),
}


def activity():
    s = st.session_state
    positions, waiting, history = st.tabs([f"Positions ({len(s.positions)})", f"Open orders ({len(s.open_orders)})",
                                           f"Order history ({len(s.orders)})"])
    with positions:
        held = account.summary()["holdings"]
        if held:
            symbol_table(pd.DataFrame(held), "trade_positions", HOLDING_COLUMNS, colour=("P&L", "P&L %"))
        else:
            st.caption("No open positions. Use the order ticket to buy your first shares.")
    with waiting:
        if not s.open_orders:
            st.caption("No limit orders waiting.")
        for o in list(s.open_orders):
            text, action = st.columns([6, 1], vertical_alignment="center")
            text.markdown(f"**{o['Side']} {o['Quantity']:g} {o['Symbol']}** at \\${o['Limit']:,.2f}, placed {o['Time']}")
            action.button("Cancel order", key=f"cancel_{o['id']}", use_container_width=True,
                          on_click=lambda i=o["id"]: s.update(open_orders=[x for x in s.open_orders if x["id"] != i]))
    with history:
        if s.orders:
            st.dataframe(pd.DataFrame(s.orders), hide_index=True, use_container_width=True, column_config=ORDER_COLUMNS)
        else:
            st.caption("No orders yet.")


def render():
    symbol = st.session_state.symbol
    try:
        q = fetch_quote(symbol)
    except LookupError:
        q = {}
    with panel("trade_header"):
        if q:
            header(symbol, q)
        else:
            st.warning(f"No quote for {symbol} right now. Pick another symbol or try again shortly.")
    watch, centre, order = st.columns([1.35, 3.55, 1.25])
    with watch, panel("watch"):
        st.text_input("Find a symbol", key="trade_find", on_change=load_symbol, placeholder="Find a symbol",
                      label_visibility="collapsed")
        quotes = fetch_quotes(st.session_state.watchlist)
        frame = pd.DataFrame([{"Symbol": s, "Price": market.price(x), "Change %": market.change_pct(x)}
                              for s, x in quotes.items()])
        if frame.empty:
            st.caption("Your watchlist is empty.")
        else:
            symbol_table(frame, "watch", {"Price": C.NumberColumn(format="%.2f"),
                                          "Change %": C.NumberColumn("Change", format="%+.2f%%")},
                         height=min(35 * (len(frame) + 1) + 3, 500))
    with centre, panel("chart"):
        chart(symbol)
    with order, panel("ticket"):
        ticket(symbol, market.price(q))
    with panel("activity"):
        activity()
