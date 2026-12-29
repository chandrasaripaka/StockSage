"""TradeCopy: paper-trading terminal. Run with: streamlit run app_tradecopy.py"""
import streamlit as st

st.set_page_config(page_title="TradeCopy", page_icon="📈", layout="wide", initial_sidebar_state="collapsed")

from tradecopy import account, nav, theme  # noqa: E402  (page config must come first)
from tradecopy.screens import (community, copying, daytrade, markets, portfolio, settings, strategies, trade)  # noqa: E402

st.markdown(theme.CSS, unsafe_allow_html=True)
account.init()
account.fill_open_orders()

with st.container(key="topbar"):
    brand, menu, equity = st.columns([1.25, 6.4, 1.6], vertical_alignment="center")
    brand.html('<div class="brand">TradeCopy<small>PAPER</small></div>')
    with menu:
        screen = nav.tabs("Screen", nav.SCREENS, "nav")
    s = account.summary()
    equity.html(f'<div class="acct">Account value<b>{theme.money(s["equity"])} '
                f'<span class="{theme.tone(s["pnl"])}" style="font-size:0.8rem">{theme.signed_money(s["pnl"])}</span></b></div>')

{"Markets": markets, "Trade": trade, "Copy trading": copying, "Portfolio": portfolio, "Day trading": daytrade,
 "Strategies": strategies, "Community": community, "Settings": settings}[screen].render()

st.html('<div class="foot">Paper trading with virtual money. Market data from Yahoo Finance, may be delayed. Not investment advice.</div>')
