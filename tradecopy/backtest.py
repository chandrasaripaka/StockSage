"""Long-only backtest: act on the bar after a signal, at its opening price, with a cost per trade."""
import pandas as pd


def run(data, signals, cost_pct=0.05, start=10_000.0):
    """data has Open/Close; signals is 1 (buy), -1 (sell) or 0 per bar. Returns (equity, trades)."""
    cash, shares, entry, trades, equity = start, 0.0, None, [], []
    pending, cost = 0, cost_pct / 100
    for when, opened, closed, signal in zip(data.index, data["Open"], data["Close"], signals):
        if pending == 1 and not shares:
            shares, entry = cash * (1 - cost) / opened, (when, opened, cash)
            cash = 0.0
        elif pending == -1 and shares:
            cash, shares = shares * opened * (1 - cost), 0.0
            trades.append((*entry, when, opened, cash, "Signal"))
        equity.append(cash + shares * closed)
        pending = signal
    if shares:
        cash = shares * data["Close"].iloc[-1] * (1 - cost)
        equity[-1] = cash
        trades.append((*entry, data.index[-1], data["Close"].iloc[-1], cash, "End of test"))
    frame = pd.DataFrame([{"Bought": a, "Buy price": b, "Sold": d, "Sell price": e, "P&L": f - c,
                           "P&L %": (f / c - 1) * 100, "Closed by": g} for a, b, c, d, e, f, g in trades])
    return pd.Series(equity, index=data.index), frame
