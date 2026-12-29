"""The paper account: cash, positions, orders and copied portfolios. Lives in the session only."""
from datetime import datetime

import streamlit as st

from quotes import fetch_quotes

from .market import change, price

START_CASH = 10_000.0

# Sample profiles. Holdings are illustrative; all returns shown for them come from real prices.
TRADERS = [
    {"name": "TechTrader92", "initials": "TT", "style": "Growth and innovation",
     "about": "Large technology companies", "holdings": ["AAPL", "NVDA", "AMD", "MSFT", "GOOGL"]},
    {"name": "ValueHunter", "initials": "VH", "style": "Value and dividends",
     "about": "Steady, dividend-paying companies", "holdings": ["JNJ", "PG", "KO", "VZ", "T"]},
    {"name": "CryptoKing", "initials": "CK", "style": "High-risk crypto stocks",
     "about": "Exchanges, miners and crypto payments", "holdings": ["COIN", "MSTR", "XYZ", "RIOT", "MARA"]},
    {"name": "SwingTrader", "initials": "ST", "style": "Swing trading",
     "about": "Short to medium-term technical setups", "holdings": ["NFLX", "PYPL", "META", "SHOP", "ADBE"]},
]


def init():
    defaults = {
        "cash": START_CASH, "positions": {}, "orders": [], "open_orders": [], "copies": [], "realized": [],
        "watchlist": ["AAPL", "MSFT", "NVDA", "TSLA", "AMZN", "GOOGL", "META", "BTC-USD"],
        "symbol": "AAPL", "journal": [], "posts": None, "order_seq": 0,
        "prefs": {"loss_limit": 2.0, "max_position": 5.0, "risk_per_trade": 1.0, "name": "You"},
    }
    for key, value in defaults.items():
        st.session_state.setdefault(key, value)


def reset():
    for key in ("cash", "positions", "orders", "open_orders", "copies", "realized", "order_seq"):
        st.session_state.pop(key, None)
    init()


def now():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def held(symbol):
    return st.session_state.positions.get(symbol, {}).get("qty", 0.0)


def execute(side, symbol, qty, at, note="Market"):
    """Fill an order at a price. Returns an error message, or None when filled."""
    s = st.session_state
    if qty <= 0 or at <= 0:
        return "Enter a quantity above zero."
    if side == "Buy":
        if qty * at > s.cash + 0.005:
            return "Not enough cash for this order."
        pos = s.positions.get(symbol, {"qty": 0.0, "avg": 0.0})
        total = pos["qty"] + qty
        s.positions[symbol] = {"qty": total, "avg": (pos["qty"] * pos["avg"] + qty * at) / total}
        s.cash -= qty * at
        gain = None
    else:
        pos = s.positions.get(symbol)
        if not pos or qty > pos["qty"] + 1e-9:
            return f"You only hold {held(symbol):g} {symbol}."
        gain = (at - pos["avg"]) * qty
        pos["qty"] -= qty
        if pos["qty"] < 1e-6:
            del s.positions[symbol]
        s.cash += qty * at
        s.realized.append({"time": now(), "symbol": symbol, "gain": gain})
    s.orders.insert(0, {"Time": now(), "Symbol": symbol, "Side": side, "Type": note, "Quantity": qty,
                        "Price": at, "Total": qty * at, "Realised P&L": gain})
    return None


def place_limit(side, symbol, qty, limit):
    s = st.session_state
    if qty <= 0 or limit <= 0:
        return "Enter a quantity and price above zero."
    if side == "Buy" and qty * limit > s.cash:
        return "Not enough cash for this order."
    if side == "Sell" and qty > held(symbol) + 1e-9:
        return f"You only hold {held(symbol):g} {symbol}."
    s.order_seq += 1
    s.open_orders.append({"id": s.order_seq, "Time": now(), "Symbol": symbol, "Side": side,
                          "Quantity": qty, "Limit": limit})
    return None


def fill_open_orders():
    """Fill waiting limit orders whose price has been reached; runs on each page refresh."""
    s = st.session_state
    if not s.open_orders:
        return
    quotes = fetch_quotes([o["Symbol"] for o in s.open_orders])
    waiting = []
    for o in s.open_orders:
        last = price(quotes.get(o["Symbol"], {}))
        reached = last and (last <= o["Limit"] if o["Side"] == "Buy" else last >= o["Limit"])
        if not reached:
            waiting.append(o)
            continue
        error = execute(o["Side"], o["Symbol"], o["Quantity"], last, "Limit")
        st.toast(f"Limit order for {o['Symbol']} " + (f"cancelled: {error}" if error else f"filled at ${last:,.2f}"))
    s.open_orders = waiting


def start_copy(trader, amount):
    s = st.session_state
    if amount > s.cash:
        return "Not enough cash."
    quotes = fetch_quotes(trader["holdings"])
    prices = {sym: price(q) for sym, q in quotes.items() if price(q)}
    if not prices:
        return "Prices are unavailable right now. Try again shortly."
    share = amount / len(prices)
    s.copies.append({"name": trader["name"], "cost": amount, "since": now(),
                     "holdings": {sym: share / p for sym, p in prices.items()}, "entry": prices})
    s.cash -= amount
    return None


def copy_value(copy, quotes):
    return sum(q * (price(quotes.get(sym, {})) or copy["entry"][sym]) for sym, q in copy["holdings"].items())


def stop_copy(name):
    s = st.session_state
    for c in [c for c in s.copies if c["name"] == name]:
        value = copy_value(c, fetch_quotes(c["holdings"]))
        s.cash += value
        s.realized.append({"time": now(), "symbol": f"Copy: {name}", "gain": value - c["cost"]})
        s.copies.remove(c)


def summary():
    """Everything the header and portfolio need, valued at the latest prices."""
    s = st.session_state
    symbols = set(s.positions) | {sym for c in s.copies for sym in c["holdings"]}
    quotes = fetch_quotes(symbols) if symbols else {}
    today = datetime.now().strftime("%Y-%m-%d")
    holdings, day = [], 0.0
    for sym, pos in s.positions.items():
        q = quotes.get(sym, {})
        last = price(q) or pos["avg"]
        value, cost = pos["qty"] * last, pos["qty"] * pos["avg"]
        # Shares bought today only gain from their purchase price, not from yesterday's close
        bought = min(pos["qty"], sum(o["Quantity"] for o in s.orders
                                     if o["Symbol"] == sym and o["Side"] == "Buy" and o["Time"].startswith(today)))
        day += (pos["qty"] - bought) * change(q) + bought * (last - pos["avg"])
        holdings.append({"Symbol": sym, "Name": q.get("shortName", sym), "Quantity": pos["qty"],
                         "Avg price": pos["avg"], "Last price": last, "Value": value,
                         "P&L": value - cost, "P&L %": (value / cost - 1) * 100 if cost else 0.0})
    copied = [(c, copy_value(c, quotes)) for c in s.copies]
    day += sum(v - c["cost"] for c, v in copied if c["since"].startswith(today))
    day += sum(r["gain"] for r in s.realized if r["time"].startswith(today))
    invested = sum(h["Value"] for h in holdings)
    copy_total = sum(v for _, v in copied)
    equity = s.cash + invested + copy_total
    return {"holdings": holdings, "copies": copied, "cash": s.cash, "invested": invested,
            "copied": copy_total, "equity": equity, "pnl": equity - START_CASH, "today": day}
