"""The one entry point: stock analysis at /, TradeCopy at /tradecopy. Run with: streamlit run app.py"""
import streamlit as st

st.navigation([
    st.Page("stock_app.py", title="Stock Analysis Tool", default=True),
    st.Page("app_tradecopy.py", title="TradeCopy", url_path="tradecopy"),
], position="hidden").run()  # each page draws its own link to the other
