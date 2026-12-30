import streamlit as st

from quotes import fetch_quotes

from .. import market
from ..nav import go, symbol_table, tabs
from ..theme import money, panel, pct, spark, tone

C = st.column_config
COLUMNS = {
    "Symbol": C.TextColumn(width="small"), "Name": C.TextColumn(width="medium"),
    "Price": C.NumberColumn(format="dollar"), "Change %": C.NumberColumn(format="%+.2f%%"),
    "High": C.NumberColumn("Day high", format="dollar"), "Low": C.NumberColumn("Day low", format="dollar"),
    "Volume": C.NumberColumn(format="compact"), "Market cap": C.NumberColumn(format="compact"),
    "30-day trend": C.LineChartColumn(width="medium"),
}


def index_tiles():
    quotes = fetch_quotes(market.INDICES)
    history = market.closes(market.INDICES, "1mo")
    for col, (sym, name) in zip(st.columns(len(market.INDICES)), market.INDICES.items()):
        q = quotes.get(sym)
        with col, panel(f"index_{sym.strip('^').replace('-', '')}"):
            if not q:
                st.html(f'<span class="muted">{name}<br>Unavailable</span>')
                continue
            move = market.change_pct(q)
            trend = spark(history[sym].dropna().tolist()) if sym in history else ""
            st.html(f'<div class="row" style="padding:0"><span class="muted">{name}</span>'
                    f'<b class="num {tone(move)}">{pct(move)}</b></div>'
                    f'<div class="num" style="font-size:1.15rem;font-weight:600;margin:2px 0 6px">'
                    f'{market.price(q):,.2f}<span class="note" style="float:right;font-weight:400">30 days</span></div>{trend}')


def leaders():
    quotes = fetch_quotes(market.MOVERS)
    ranked = sorted(quotes.items(), key=lambda kv: market.change_pct(kv[1]), reverse=True)
    active = sorted(quotes.items(), key=lambda kv: kv[1].get("volume", 0) * market.price(kv[1]), reverse=True)
    lists = {"Top gainers": [r for r in ranked if market.change_pct(r[1]) > 0][:4],
             "Top losers": [r for r in ranked[::-1] if market.change_pct(r[1]) < 0][:4],
             "Most traded by value": active[:4]}
    for col, (title, items) in zip(st.columns(3), lists.items()):
        with col, panel(title.split()[1]):
            st.markdown(f"### {title}")
            if not items:
                st.caption("None right now")
            st.html("".join(
                f'<div class="row"><span><b>{s}</b> <span class="muted">{q.get("shortName", "")[:22]}</span></span>'
                f'<span class="num">{money(market.price(q))} &nbsp;<b class="{tone(market.change_pct(q))}">'
                f'{pct(market.change_pct(q))}</b></span></div>' for s, q in items))


def render():
    index_tiles()
    leaders()
    with panel("market_list"):
        left, right = st.columns([4, 1.2], vertical_alignment="center")
        with left:
            group = tabs("Market", ["Watchlist", *market.CATEGORIES], "market_group")
        with right:
            typed = st.text_input("Find", placeholder="Open any symbol, e.g. DIS", label_visibility="collapsed",
                                  key="market_find").strip().upper()
        if typed:
            q = fetch_quotes([typed]).get(typed)
            if q:
                st.button(f"Trade {typed}: {q.get('shortName', typed)}, {money(market.price(q))}",
                          on_click=go, args=("Trade", typed), type="primary")
            else:
                st.warning(f"No quote found for {typed}. Check the symbol and try again.")
        symbols = st.session_state.watchlist if group == "Watchlist" else market.CATEGORIES[group]
        if not symbols:
            st.info("Your watchlist is empty. Open a symbol on the Trade screen and choose Add to watchlist.")
            return
        frame = market.table(symbols)
        if frame.empty:
            st.warning("Prices are unavailable right now. Try again in a few seconds.")
            return
        frame = frame.dropna(axis="columns", how="all")  # funds have no market cap
        symbol_table(frame, "markets", COLUMNS, height=min(35 * (len(frame) + 1) + 3, 458))
        st.caption("Select a row to open it on the Trade screen. Click a column heading to sort.")
