"""Market data: symbol lists, cached history and derived statistics."""
import math

import pandas as pd
import streamlit as st
import yfinance as yf

from quotes import fetch_quotes

CATEGORIES = {
    "Popular": ["AAPL", "MSFT", "NVDA", "AMZN", "GOOGL", "META", "TSLA", "AMD", "NFLX", "PLTR"],
    "Technology": ["NVDA", "AMD", "INTC", "CSCO", "IBM", "ORCL", "CRM", "ADBE"],
    "Healthcare": ["JNJ", "PFE", "UNH", "ABBV", "MRK", "LLY"],
    "Finance": ["JPM", "BAC", "GS", "V", "MA", "MS"],
    "Energy": ["XOM", "CVX", "COP", "BP", "SHEL"],
    "ETFs": ["SPY", "QQQ", "VTI", "IWM", "GLD", "TLT"],
    "Crypto": ["BTC-USD", "ETH-USD", "XRP-USD", "DOGE-USD", "ADA-USD", "SOL-USD"],
}
MOVERS = ["AAPL", "MSFT", "AMZN", "TSLA", "GOOGL", "META", "NVDA", "AMD", "NFLX", "DIS", "PYPL", "INTC",
          "CSCO", "ADBE", "CRM", "SHOP", "ZM", "ROKU", "TWLO", "SNAP", "PINS", "UBER", "LYFT", "PLTR"]
INDICES = {"^GSPC": "S&P 500", "^IXIC": "Nasdaq", "^DJI": "Dow Jones", "^VIX": "VIX", "BTC-USD": "Bitcoin"}
BENCHMARK = "SPY"


def price(quote):
    return quote.get("regularMarketPrice") or 0.0


def change(quote):
    prev = quote.get("previousClose")
    return price(quote) - prev if prev else 0.0


def change_pct(quote):
    prev = quote.get("previousClose")
    return change(quote) / prev * 100 if prev else 0.0


def is_crypto(symbol):
    return symbol.endswith("-USD")


@st.cache_data(ttl=300, show_spinner=False)
def _closes(symbols, period):
    data = yf.download(list(symbols), period=period, interval="1d", progress=False)
    if data is None or data.empty:
        raise LookupError("No price history returned")  # raising keeps failures out of the cache
    return data["Close"]


def closes(symbols, period="3mo"):
    """Daily closing prices, one column per symbol. Symbols without data are dropped."""
    symbols = tuple(sorted(set(symbols)))
    if not symbols:
        return pd.DataFrame()
    try:
        frame = _closes(symbols, period)
    except Exception:
        return pd.DataFrame()
    return frame.dropna(axis=1, how="all").ffill()


@st.cache_data(ttl=60, show_spinner=False)
def _bars(symbol, period, interval):
    data = yf.download(symbol, period=period, interval=interval, progress=False, multi_level_index=False)
    if data is None or data.empty:
        raise LookupError("No bars returned")
    if data.index.tz is not None:
        data.index = data.index.tz_convert("America/New_York").tz_localize(None)
    return data


def bars(symbol, period, interval):
    """Open/High/Low/Close/Volume bars in New York time, or an empty frame."""
    try:
        return _bars(symbol, period, interval).copy()
    except Exception:
        return pd.DataFrame()


def basket(frame, symbols):
    """Value of an equal-weight buy-and-hold basket, starting at 100."""
    held = [s for s in symbols if s in frame]
    window = frame[held].dropna() if held else pd.DataFrame()
    if len(window) < 2:
        return pd.Series(dtype=float)
    return (window / window.iloc[0]).mean(axis=1) * 100


def performance(values, crypto=False):
    """Return, annualised volatility, Sharpe (0% risk-free) and worst drop for a value series."""
    if len(values) < 3:
        return None
    returns = values.pct_change().dropna()
    year = 365 if crypto else 252
    vol = returns.std() * math.sqrt(year)
    return {
        "return": (values.iloc[-1] / values.iloc[0] - 1) * 100,
        "volatility": vol * 100,
        "sharpe": returns.mean() * year / vol if vol else 0.0,
        "drawdown": (values / values.cummax() - 1).min() * 100,
    }


def table(symbols):
    """Rows for a market list, including a 30-day trend."""
    quotes = fetch_quotes(symbols)
    history = closes(symbols, "1mo")
    return pd.DataFrame([{
        "Symbol": s, "Name": q.get("shortName", s), "Price": price(q), "Change %": change_pct(q),
        "High": q.get("dayHigh"), "Low": q.get("dayLow"), "Volume": q.get("volume"), "Market cap": q.get("marketCap"),
        "30-day trend": history[s].dropna().tolist() if s in history else [],
    } for s, q in quotes.items()])

