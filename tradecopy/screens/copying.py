import pandas as pd
import streamlit as st

from quotes import fetch_quotes

from .. import account, market
from ..nav import tabs
from ..theme import line_chart, money, panel, pct, rows, show, signed_money, spark, tone

PERIODS = {"1 month": "1mo", "3 months": "3mo", "6 months": "6mo", "1 year": "1y"}
C = st.column_config


@st.dialog("Copy this portfolio")
def copy_dialog(trader):
    cash = st.session_state.cash
    st.markdown(f"**{trader['name']}** holds {', '.join(trader['holdings'])}.")
    if cash < 10:
        st.warning("You need at least $10 in cash to copy a portfolio.")
        return
    share = st.slider("Share of your cash to use", 5, 100, 10, 5, format="%d%%", key="copy_share")
    amount = cash * share / 100
    rows([("Amount", money(amount), ""), ("Split across", f"{len(trader['holdings'])} stocks equally", ""),
          ("Cash left", money(cash - amount), "")])
    st.caption("The stocks are bought once at current prices. Later changes to the sample portfolio are not followed.")
    if st.button("Start copying", type="primary", use_container_width=True):
        error = account.start_copy(trader, amount)
        if error:
            st.error(error)
        else:
            st.toast(f"Copying {trader['name']} with {money(amount)}")
            st.rerun()


def card(trader, line, stats, copying):
    head = (f'<div style="display:flex;gap:10px;align-items:center"><div class="avatar">{trader["initials"]}</div>'
            f'<div><b>{trader["name"]}</b><div class="note">{trader["style"]}</div></div></div>')
    if stats:
        ret = stats["return"]
        head += (f'<div class="note" style="margin-top:12px">Return</div>'
                 f'<div class="num {tone(ret)}" style="font-size:1.55rem;font-weight:700;margin-bottom:6px">{pct(ret)}</div>'
                 f'{spark(line.tolist(), height=46)}')
    else:
        head += '<div class="note" style="margin:12px 0">Price history is unavailable right now.</div>'
    st.html(head)
    if stats:
        rows([("Volatility (yearly)", f"{stats['volatility']:.0f}%", ""),
              ("Worst drop", f"{stats['drawdown']:.1f}%", "")])
    st.html("".join(f'<span class="tag">{s}</span>' for s in trader["holdings"]))
    left, right = st.columns(2, gap="small")
    if copying:
        left.button("Stop copying", key=f"stop_{trader['name']}", on_click=account.stop_copy, args=(trader["name"],),
                    use_container_width=True)
    elif left.button("Copy", key=f"copy_{trader['name']}", type="primary", use_container_width=True):
        copy_dialog(trader)
    right.button("Details", key=f"view_{trader['name']}", use_container_width=True,
                 on_click=lambda: st.session_state.update(trader_view=trader["name"]))


def details(trader, frame, period):
    st.markdown(f"### {trader['name']} compared with the S&P 500")
    st.caption(f"{trader['about']}. Both lines start at 100 and use real closing prices.")
    left, right = st.columns([2, 1])
    line = market.basket(frame, trader["holdings"])
    with left:
        if len(line):
            series = {trader["name"]: line}
            bench = market.basket(frame.loc[line.index[0]:], [market.BENCHMARK])
            if len(bench):
                series["S&P 500 (SPY)"] = bench
            show(line_chart(series, 290), "copy_detail")
        else:
            st.warning("Price history is unavailable right now.")
    with right:
        quotes = fetch_quotes(trader["holdings"])
        table = pd.DataFrame([{"Symbol": s, "Price": market.price(q), "Today": market.change_pct(q),
                               period.capitalize(): (frame[s].dropna().iloc[-1] / frame[s].dropna().iloc[0] - 1) * 100
                               if s in frame else None} for s, q in quotes.items()])
        st.dataframe(table, hide_index=True, use_container_width=True,
                     column_config={"Price": C.NumberColumn(format="dollar"), "Today": C.NumberColumn(format="%+.2f%%"),
                                    period.capitalize(): C.NumberColumn(format="%+.1f%%")})


def my_copies():
    quotes = fetch_quotes({s for c in st.session_state.copies for s in c["holdings"]})
    for c in st.session_state.copies:
        value = account.copy_value(c, quotes)
        gain = value - c["cost"]
        a, b, d, e, f = st.columns([2, 1.3, 1.3, 1.6, 1], vertical_alignment="center")
        a.html(f'<b>{c["name"]}</b><div class="note">Since {c["since"][:16]}</div>')
        b.html(f'<div class="stat"><span>Invested</span><b>{money(c["cost"])}</b></div>')
        d.html(f'<div class="stat"><span>Value now</span><b>{money(value)}</b></div>')
        e.html(f'<div class="stat"><span>Profit or loss</span><b class="{tone(gain)}">'
               f'{signed_money(gain)} ({pct(gain / c["cost"] * 100)})</b></div>')
        f.button("Stop copying", key=f"mystop_{c['name']}", on_click=account.stop_copy, args=(c["name"],),
                 use_container_width=True)


def render():
    if st.session_state.copies:
        with panel("mycopies"):
            st.markdown("### Portfolios you are copying")
            my_copies()
    left, mid, right = st.columns([2.2, 1.6, 1.2], vertical_alignment="center")
    with left:
        period = tabs("Period", list(PERIODS), "copy_period")
    with mid:
        st.html('<span class="note">Sample portfolios. Returns use real prices with equal amounts in each stock.</span>')
    with right:
        order = st.selectbox("Sort by", ["Highest return", "Lowest volatility", "Smallest drop"], key="copy_sort",
                             label_visibility="collapsed")
    everything = [s for t in account.TRADERS for s in t["holdings"]] + [market.BENCHMARK]
    frame = market.closes(everything, PERIODS[period])
    entries = []
    for t in account.TRADERS:
        line = market.basket(frame, t["holdings"])
        entries.append((t, line, market.performance(line)))
    rank = {"Highest return": lambda s: -s["return"], "Lowest volatility": lambda s: s["volatility"],
            "Smallest drop": lambda s: -s["drawdown"]}[order]
    entries.sort(key=lambda e: rank(e[2]) if e[2] else float("inf"))
    active = {c["name"] for c in st.session_state.copies}
    for col, (t, line, stats) in zip(st.columns(4), entries):
        with col, panel(f"trader_{t['name']}"):
            card(t, line, stats, t["name"] in active)
    chosen = st.session_state.get("trader_view") or entries[0][0]["name"]
    with panel("detail"):
        details(next(t for t in account.TRADERS if t["name"] == chosen), frame, period)
