from datetime import datetime
from zoneinfo import ZoneInfo

import pandas as pd
import plotly.graph_objects as go_
import streamlit as st

from quotes import fetch_quote

from .. import account, market
from ..nav import go, tabs
from ..theme import (ACCENT, DOWN, LINE, SERIES, TEXT, WARN, bar_labels, candles, compact, label_axis, money, panel, pct,
                     rows, show, signed_money, stat, strip, style, tone)

SESSIONS = [("Closed", 0, 4, "#2A313C"), ("Pre-market", 4, 9.5, "#3B4C74"), ("Regular hours", 9.5, 16, "#1C6A55"),
            ("After hours", 16, 20, "#6B5220"), ("Closed", 20, 24, "#2A313C")]


def session_bar():
    now = datetime.now(ZoneInfo("America/New_York"))
    hour = now.hour + now.minute / 60
    current = "Closed" if now.weekday() >= 5 else next(n for n, a, b, _ in SESSIONS if a <= hour < b)
    colour = {"Regular hours": "up", "Closed": "muted"}.get(current, "")
    strip(stat("New York time", now.strftime("%a %d %b, %H:%M"), big=True), stat("Session", current, colour, big=True))
    blocks = "".join(f'<div style="width:{(b - a) / 24 * 100:.3f}%;background:{c};padding:5px 8px;font-size:0.74rem;'
                     f'overflow:hidden;white-space:nowrap">{n}</div>' for n, a, b, c in SESSIONS)
    ticks = "".join(f'<span style="position:absolute;left:{h / 24 * 100:.3f}%;transform:translateX(-50%)">{t}</span>'
                    for h, t in ((4, "4:00"), (9.5, "9:30"), (16, "16:00"), (20, "20:00")))
    st.html(f'<div style="position:relative;margin-top:10px"><div style="display:flex;gap:2px;border-radius:5px;'
            f'overflow:hidden;color:{TEXT}">{blocks}</div><div style="position:absolute;top:-4px;bottom:16px;width:2px;'
            f'background:#fff;left:{hour / 24 * 100:.3f}%"></div>'
            f'<div class="note" style="position:relative;height:18px;margin-top:3px">{ticks}</div></div>')
    st.caption("US market hours. Exchange holidays are not marked.")


def intraday():
    a, b, c = st.columns([1.2, 2.4, 1.2], vertical_alignment="center")
    symbol = a.text_input("Symbol", st.session_state.symbol, key="day_symbol", label_visibility="collapsed").strip().upper()
    with b:
        span = tabs("Bars", ["Today, 5 min", "5 days, 5 min", "5 days, 15 min"], "day_span")
    c.button(f"Trade {symbol}", on_click=go, args=("Trade", symbol), use_container_width=True, disabled=not symbol)
    period, interval = {"Today, 5 min": ("1d", "5m"), "5 days, 5 min": ("5d", "5m"), "5 days, 15 min": ("5d", "15m")}[span]
    data = market.bars(symbol, period, interval) if symbol else pd.DataFrame()
    if data.empty:
        st.warning(f"No intraday data for {symbol or 'that symbol'}. Check the symbol or try again shortly.")
        return
    day = data.index.normalize()
    typical = (data["High"] + data["Low"] + data["Close"]) / 3
    vwap = (typical * data["Volume"]).groupby(day).cumsum() / data["Volume"].groupby(day).cumsum()
    last, now_vwap = data["Close"].iloc[-1], vwap.iloc[-1]
    today = data[day == day[-1]]
    strip(stat("Last", money(last), big=True), stat("VWAP (day)", money(now_vwap), big=True),
          stat("Against VWAP", pct((last / now_vwap - 1) * 100), tone(last - now_vwap), big=True),
          stat("Day range", f"{money(today['Low'].min())} to {money(today['High'].max())}", big=True),
          stat("Shares traded today", compact(today["Volume"].sum()), big=True))
    left, right = st.columns([2.3, 1])
    with left:
        st.markdown("### Price and VWAP")
        x = bar_labels(data.index, daily=False)
        fig = go_.Figure(candles(data, x, symbol))
        for i, (_, part) in enumerate(vwap.groupby(day)):  # VWAP restarts each day, so draw each day separately
            fig.add_scatter(x=bar_labels(part.index, daily=False), y=part, name="VWAP", mode="lines", legendgroup="vwap", showlegend=i == 0,
                            line=dict(color=SERIES[0], width=2), hovertemplate="%{y:,.2f}")
        style(fig, 380)
        label_axis(fig, data.index, daily=False)
        show(fig, "intraday")
    with right:
        st.markdown("### Share of volume by hour")
        by_hour = data["Volume"].groupby(data.index.hour).sum()
        share = by_hour / by_hour.sum() * 100
        fig = go_.Figure(go_.Bar(x=[f"{h}:00" for h in share.index], y=share.values,
                                 marker=dict(color=ACCENT, cornerradius=4), hovertemplate="%{x}: %{y:.1f}%<extra></extra>"))
        style(fig, 380, legend=False).update_layout(hovermode="closest", bargap=0.35)
        fig.update_xaxes(type="category")
        fig.update_yaxes(ticksuffix="%")
        show(fig, "hours")
    st.caption("New York time. The first and last bars of the day usually carry the most volume; 9:00 covers 9:30 to 10:00 only.")


def sizing():
    prefs, s = st.session_state.prefs, account.summary()
    left, right = st.columns(2)
    with left, panel("sizer"):
        st.markdown("### Position size")
        symbol = st.text_input("Symbol", st.session_state.symbol, key="size_symbol").strip().upper()
        try:
            last = market.price(fetch_quote(symbol))
        except LookupError:
            st.warning("No quote for that symbol.")
            return
        daily = market.bars(symbol, "3mo", "1d")
        atr = None
        if len(daily) > 15:
            prev = daily["Close"].shift()
            ranges = pd.concat([daily["High"] - daily["Low"], (daily["High"] - prev).abs(), (daily["Low"] - prev).abs()], axis=1)
            atr = ranges.max(axis=1).tail(14).mean()
        a, b = st.columns(2)
        entry = a.number_input("Entry price ($)", min_value=0.0001, value=float(round(last, 2)) or 0.0001, key=f"entry_{symbol}")
        stop = b.number_input("Stop price ($)", min_value=0.0, value=float(round(max(last - 2 * (atr or last * 0.02), 0), 2)),
                              key=f"stop_{symbol}", help="Starts two average daily ranges (ATR) below the last price.")
        if stop >= entry:
            st.warning("Set the stop below the entry price.")
            return
        budget = s["equity"] * prefs["risk_per_trade"] / 100
        cap = s["equity"] * prefs["max_position"] / 100
        by_risk, by_cap = budget / (entry - stop), cap / entry
        shares = min(by_risk, by_cap)
        strip(stat("Buy up to", f"{shares:,.2f} shares", big=True), stat("Costs", money(shares * entry), big=True),
              stat("Loss if stopped", money(-shares * (entry - stop)), "down", big=True))
        rows([("Average daily range (14 days)", money(atr) if atr else "–", ""),
              (f"Risk budget ({prefs['risk_per_trade']:g}% of account)", money(budget), ""),
              (f"Position cap ({prefs['max_position']:g}% of account)", money(cap), ""),
              ("Limited by", "Position cap" if by_cap < by_risk else "Risk budget", "")])
    with right, panel("limits"):
        st.markdown("### Daily loss limit")
        limit = (s["equity"] - s["today"]) * prefs["loss_limit"] / 100
        used = max(0, -s["today"]) / limit * 100 if limit else 0
        colour = DOWN if used >= 100 else WARN if used >= 75 else ACCENT
        strip(stat("Today", signed_money(s["today"]), tone(s["today"]), big=True), stat("Limit", money(-limit), big=True),
              stat("Used", f"{used:.0f}%", big=True))
        st.html(f'<div style="height:10px;background:{LINE};border-radius:4px;margin:10px 0"><div style="height:10px;'
                f'border-radius:4px;width:{min(used, 100):.1f}%;background:{colour}"></div></div>')
        if used >= 100:
            st.error("You have reached today's loss limit. Consider stopping for the day.")
        elif used >= 75:
            st.warning("You are close to today's loss limit.")
        st.caption("The limit is a warning only and does not block orders. Change it in Settings.")


def journal():
    entries = st.session_state.journal
    left, right = st.columns([1, 1.6])
    with left, panel("journal_form"), st.form("journal_entry", border=False, clear_on_submit=True):
        st.markdown("### New entry")
        a, b = st.columns(2)
        symbol = a.text_input("Symbol")
        gain = b.number_input("Profit or loss ($)", value=0.0, step=1.0)
        side = a.selectbox("Direction", ["Long", "Short"])
        setup = b.selectbox("Strategy", ["Scalping", "Momentum", "Breakout", "Reversal", "Trend following", "Other"])
        mood = a.selectbox("Mood before the trade", ["Calm", "Confident", "Anxious", "Rushed", "Tired"])
        condition = b.selectbox("Market", ["Trending", "Ranging", "Volatile", "Quiet"])
        why = st.text_area("Why you took it", height=80)
        lesson = st.text_area("What you learned", height=80)
        if st.form_submit_button("Save entry", type="primary", use_container_width=True):
            if symbol.strip():
                entries.insert(0, {"Date": account.now()[:10], "Symbol": symbol.strip().upper(), "Direction": side,
                                   "P&L": gain, "Strategy": setup, "Mood": mood, "Market": condition,
                                   "Why": why, "Lesson": lesson})
            else:
                st.warning("Enter a symbol first.")
    with right, panel("journal_list"):
        st.markdown("### Entries")
        if not entries:
            st.caption("Nothing here yet. Saved entries and your win rate will appear in this space.")
            return
        frame = pd.DataFrame(entries)
        wins = (frame["P&L"] > 0).sum()
        strip(stat("Entries", len(frame), big=True), stat("Won", f"{wins / len(frame):.0%}", big=True),
              stat("Total", signed_money(frame["P&L"].sum()), tone(frame["P&L"].sum()), big=True))
        st.dataframe(frame, hide_index=True, use_container_width=True,
                     column_config={"P&L": st.column_config.NumberColumn(format="dollar")})


def render():
    with panel("session"):
        session_bar()
    view = tabs("View", ["Intraday chart", "Position size and limits", "Journal"], "day_view")
    if view == "Intraday chart":
        with panel("intraday"):
            intraday()
    elif view == "Journal":
        journal()
    else:
        sizing()
