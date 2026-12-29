"""Forex and crypto pairs: pair details, three scalping setups and a long/short backtest.

Bars are Open/High/Low/Close frames indexed by naive New York time, as market.bars() returns them.
No setup uses volume: Yahoo reports none for forex and often none for crypto.
"""
from dataclasses import dataclass

import numpy as np
import pandas as pd

NEW_YORK, LONDON = "America/New_York", "Europe/London"


@dataclass(frozen=True)
class Pair:
    label: str
    symbol: str
    cost: float        # assumed round trip cost: pips for forex, percent for crypto
    crypto: bool = False

    @property
    def pip(self):
        """Price size of one pip. Crypto costs and results are in percent, so it has none."""
        if self.crypto:
            return None
        return 0.01 if self.label.endswith("JPY") else 0.0001

    @property
    def unit(self):
        return "%" if self.crypto else "pips"

    @property
    def decimals(self):
        """Decimal places to show a price with."""
        if self.crypto:
            return 5 if self.label.endswith("/BTC") else 2
        return 3 if self.label.endswith("JPY") else 5


# The costs are assumptions, not quotes. The screen lets the user change them.
# USD/JPY comes first, so it is the default: its prices are finely quoted, while EUR/USD ones are not (see is_coarse).
FOREX = [Pair("USD/JPY", "USDJPY=X", 1.0), Pair("EUR/USD", "EURUSD=X", 0.8), Pair("GBP/USD", "GBPUSD=X", 1.2),
         Pair("AUD/USD", "AUDUSD=X", 1.0), Pair("USD/CAD", "USDCAD=X", 1.5), Pair("USD/CHF", "USDCHF=X", 1.5),
         Pair("EUR/GBP", "EURGBP=X", 1.2), Pair("EUR/JPY", "EURJPY=X", 1.5)]
CRYPTO = [Pair("BTC/USD", "BTC-USD", 0.12, True), Pair("ETH/USD", "ETH-USD", 0.12, True),
          Pair("SOL/USD", "SOL-USD", 0.15, True), Pair("ETH/BTC", "ETH-BTC", 0.15, True)]

# label: (history to load, bar size, minutes per bar). One minute bars are left out: many forex ones are flat.
BARS = {"5 min": ("1mo", "5m", 5), "15 min": ("60d", "15m", 15), "1 hour": ("2y", "1h", 60)}
SESSIONS = ["All day", "London", "New York", "London-New York overlap"]


# ---------- time ----------
def london_time(index):
    """Naive New York times as London wall clock times, following both countries' clock changes."""
    # In the repeated hour when New York clocks go back, the first copy of a time is still summer time.
    local = index.tz_localize(NEW_YORK, ambiguous=~index.duplicated(), nonexistent="shift_forward")
    return local.tz_convert(LONDON).tz_localize(None)


def _minutes(index):
    return np.asarray(index.hour * 60 + index.minute)


def in_session(index, session):
    """Which bars start inside the session. London and New York both mean 08:00 to 17:00 local time."""
    if session == "All day":
        return np.ones(len(index), dtype=bool)
    ny = _minutes(index)
    ldn = _minutes(london_time(index))
    new_york, london = (ny >= 480) & (ny < 1020), (ldn >= 480) & (ldn < 1020)
    return {"London": london, "New York": new_york, "London-New York overlap": london & new_york}[session]


def weekend_close(index, bar_minutes):
    """Forex bars at or after the Friday cut-off (16:30 New York) and before the Sunday open."""
    day, start = np.asarray(index.dayofweek), _minutes(index)
    return (((day == 4) & (start + bar_minutes >= 990)) | (day == 5) | ((day == 6) & (start < 1020)))


# ---------- indicators ----------
def ema(series, period):
    return series.ewm(span=period, adjust=False).mean()


def _wilder(series, period):
    return series.ewm(alpha=1 / period, adjust=False, min_periods=period).mean()


def atr(data, period=14):
    previous = data["Close"].shift()
    ranges = pd.concat([data["High"] - data["Low"], (data["High"] - previous).abs(), (data["Low"] - previous).abs()], axis=1)
    return _wilder(ranges.max(axis=1), period)


def rsi(close, period=14):
    change = close.diff()
    up, down = _wilder(change.clip(lower=0), period), _wilder(-change.clip(upper=0), period)
    return (100 * up / (up + down)).where((up + down) != 0, 50.0).where(up.notna())


def _signals(index, buy, sell):
    return pd.Series(np.where(buy, 1, np.where(sell, -1, 0)), index=index)


# ---------- setups: each value uses only bars up to and including its own ----------
def trend_pullback(data, fast=20, slow=50):
    """In a trend, price dips to the fast average and then closes back on the trend side of it."""
    close, opened = data["Close"], data["Open"]
    quick, steady = ema(close, fast), ema(close, slow)
    warm = np.arange(len(data)) >= slow
    dipped = (data["Low"] <= quick) | (close.shift() <= quick.shift())
    popped = (data["High"] >= quick) | (close.shift() >= quick.shift())
    buy = warm & (quick > steady) & dipped & (close > quick) & (close > opened)
    sell = warm & (quick < steady) & popped & (close < quick) & (close < opened)
    return _signals(data.index, buy, sell)


def range_fade(data, window=20, width=2.0, rsi_period=14, extreme=30, trend_limit=1.0, fast=20, slow=50):
    """A close outside the Bollinger band with an extreme RSI, taken only while the trend is weak."""
    close = data["Close"]
    middle, spread = close.rolling(window).mean(), close.rolling(window).std(ddof=0)
    strength = rsi(close, rsi_period)
    weak = (ema(close, fast) - ema(close, slow)).abs() < trend_limit * atr(data)
    weak &= np.arange(len(data)) >= slow
    buy = weak & (close < middle - width * spread) & (strength < extreme)
    sell = weak & (close > middle + width * spread) & (strength > 100 - extreme)
    return _signals(data.index, buy, sell)


def london_breakout(data, until=11):
    """First close outside the 00:00 to 08:00 London range, from 08:00 until 11:00. One signal a day."""
    local = london_time(data.index)
    day, hour = np.asarray(local.normalize()), np.asarray(local.hour)
    early, window = hour < 8, (hour >= 8) & (hour < until)

    def so_far(column, how):
        values = pd.Series(np.where(early, data[column], np.nan))
        return getattr(values.groupby(day), how)().groupby(day).ffill().to_numpy()

    high, low = so_far("High", "cummax"), so_far("Low", "cummin")
    enough = pd.Series(early).groupby(day).cumsum().to_numpy() >= 4  # skip days with barely any early bars
    close = data["Close"].to_numpy()
    up, down = window & enough & (close > high), window & enough & (close < low)
    first = pd.Series(up | down)
    first &= first.groupby(day).cumsum() == 1
    return _signals(data.index, up & first.to_numpy(), down & first.to_numpy())


STRATEGIES = {"Trend pullback": trend_pullback, "Range fade": range_fade, "London open breakout": london_breakout}
ABOUT = {
    "Trend pullback": "With the trend: price dips to the fast average, then closes back beyond it.",
    "Range fade": "Against a stretched move: a close outside the Bollinger band with an extreme RSI, only when the trend is weak.",
    "London open breakout": "The first close outside the midnight to 08:00 London range, until 11:00. One trade a day.",
}


# ---------- backtest ----------
COLUMNS = ["side", "signal_time", "entry_time", "entry", "exit_time", "exit", "stop", "target", "reason", "bars",
           "gross", "cost", "net", "r", "leverage", "pnl", "cost_money", "entry_i", "exit_i"]


def backtest(data, signals, pair, *, cost=None, slippage=0.0, bar_minutes=5, stop_atr=1.5, target_multiple=1.5,
             max_bars=24, session="All day", risk_pct=0.5, max_leverage=30.0, atr_period=14, start=10_000.0):
    """Trade the signals long and short, one position at a time. Returns (equity per bar, trades).

    cost and slippage are per round trip, in pips for forex and percent for crypto. Each trade risks
    risk_pct of current equity between entry and stop, using at most max_leverage times equity.
    gross, cost and net are in pips or percent; r is the net result as a multiple of the risk.
    """
    cost = pair.cost if cost is None else cost
    index = data.index
    opened, high, low, close = (data[c].to_numpy(dtype=float) for c in ("Open", "High", "Low", "Close"))
    signal = np.asarray(signals)
    ranges = atr(data, atr_period).to_numpy()
    fx = not pair.crypto
    stamps = index.values
    gap = np.append(False, np.diff(stamps) > np.timedelta64(3 * bar_minutes, "m"))
    allowed = in_session(index, session) & ~gap
    closing = np.zeros(len(data), dtype=bool)
    if fx:
        minute = _minutes(index)
        closing = weekend_close(index, bar_minutes)
        closing |= np.append(np.diff(stamps) > np.timedelta64(24, "h"), False)
        allowed &= ~closing & ~((minute >= 990) & (minute < 1050))  # thin hour around the 17:00 rollover

    balance, position, trades = start, None, []
    equity = np.empty(len(data))
    for i in range(len(data)):
        if position is None and i and signal[i - 1] and allowed[i] and ranges[i - 1] > 0 and balance > 0:
            side, entry, distance = int(signal[i - 1]), opened[i], stop_atr * ranges[i - 1]
            total = cost + slippage
            price_cost = total / 100 * entry if pair.crypto else total * pair.pip
            position = dict(side=side, entry=entry, entry_i=i, stop=entry - side * distance,
                            target=entry + side * distance * target_multiple, distance=distance, cost=price_cost,
                            leverage=min(risk_pct / 100 * entry / distance, max_leverage))
        if position is None:
            equity[i] = balance
            continue
        p, side = position, position["side"]
        held = i - p["entry_i"] + 1
        worst, best = (low[i], high[i]) if side == 1 else (high[i], low[i])
        price, reason = None, None
        if held > 1 and side * (opened[i] - p["stop"]) <= 0:
            price, reason = opened[i], "Stop (gap)"
        elif side * (worst - p["stop"]) <= 0:  # checked before the target: assume the stop came first
            price, reason = p["stop"], "Stop"
        elif side * (best - p["target"]) >= 0:
            price, reason = p["target"], "Target"
        elif closing[i]:
            price, reason = close[i], "Weekend"
        elif held >= max_bars:
            price, reason = close[i], "Time"
        elif i == len(data) - 1:
            price, reason = close[i], "End of data"
        move = side * ((close[i] if price is None else price) - p["entry"])
        value = max(balance * (1 + p["leverage"] * (move - p["cost"]) / p["entry"]), 0.0)
        equity[i] = value
        if price is None:
            continue

        def units(amount):
            return amount / p["entry"] * 100 if pair.crypto else amount / pair.pip

        trades.append(dict(
            side="Long" if side == 1 else "Short", signal_time=index[p["entry_i"] - 1], entry_time=index[p["entry_i"]],
            entry=p["entry"], exit_time=index[i], exit=price, stop=p["stop"], target=p["target"], reason=reason,
            bars=held, gross=units(move), cost=units(p["cost"]), net=units(move - p["cost"]),
            r=(move - p["cost"]) / p["distance"], leverage=p["leverage"], pnl=value - balance,
            cost_money=balance * p["leverage"] * p["cost"] / p["entry"], entry_i=p["entry_i"], exit_i=i))
        balance, position = value, None
    return pd.Series(equity, index=index), pd.DataFrame(trades, columns=COLUMNS)


def run(data, strategy, pair, params=None, **settings):
    """Signals for one setup, then the backtest."""
    return backtest(data, STRATEGIES[strategy](data, **(params or {})), pair, **settings)


# ---------- results ----------
def break_even(target, stop, cost):
    """Share of trades that must win to break even. Above 1 means no win rate is enough."""
    return (stop + cost) / (target + stop) if target + stop > 0 else None


def _part(trades):
    """Count, share won and average result of a set of trades."""
    if trades.empty:
        return dict(trades=0, win_rate=None, avg_net=None)
    return dict(trades=len(trades), win_rate=float((trades["net"] > 0).mean()), avg_net=float(trades["net"].mean()))


def summarise(equity, trades, bar_minutes=5, start=10_000.0):
    peak = np.maximum.accumulate(np.maximum(equity.to_numpy(), start)) if len(equity) else np.array([start])
    result = _part(trades)
    result["net_return"] = (equity.iloc[-1] / start - 1) * 100 if len(equity) else 0.0
    result["drawdown"] = float((equity.to_numpy() / peak - 1).min() * 100) if len(equity) else 0.0
    empty = dict(profit_factor=None, avg_gross=None, avg_cost=None, avg_hold=None, break_even=None, total_cost=0.0)
    result.update(empty)
    if not trades.empty:
        won, lost = trades.loc[trades["pnl"] > 0, "pnl"].sum(), -trades.loc[trades["pnl"] < 0, "pnl"].sum()
        wins, losses = trades.loc[trades["r"] > 0, "r"], trades.loc[trades["r"] <= 0, "r"]
        average_win = wins.mean() if len(wins) else 0.0
        average_loss = -losses.mean() if len(losses) else 0.0
        result.update(
            profit_factor=float(won / lost) if lost else None,
            avg_gross=float(trades["gross"].mean()), avg_cost=float(trades["cost"].mean()),
            avg_hold=float(trades["bars"].mean() * bar_minutes), total_cost=float(trades["cost_money"].sum()),
            # undefined until there is at least one winner and one loser to average
            break_even=float(average_loss / (average_win + average_loss)) if len(wins) and len(losses) else None)
    return result


def halves(equity, trades):
    """The same figures for the first and second half of the period, split by entry time."""
    if equity.empty:
        return []
    middle = equity.index[0] + (equity.index[-1] - equity.index[0]) / 2
    out = []
    for name, part in (("First half", trades[trades["entry_time"] < middle]),
                       ("Second half", trades[trades["entry_time"] >= middle])):
        figures = _part(part)
        figures["net_return"] = 0.0
        if len(part):
            after = equity.iloc[part["exit_i"].astype(int)].to_numpy()
            figures["net_return"] = float((np.prod(after / (after - part["pnl"].to_numpy())) - 1) * 100)
        out.append((name, figures))
    return out


def median_range(data, pair):
    """Typical High minus Low of one bar, in pips for forex and percent for crypto."""
    spread = data["High"] - data["Low"]
    return float((spread / data["Close"] * 100).median() if pair.crypto else spread.median() / pair.pip)


def price_step(data, pair):
    """Typical gap between neighbouring price levels in the data, in pips for forex and percent for crypto."""
    levels = np.unique(data["Close"].to_numpy(dtype=float).round(7))
    if len(levels) < 2:
        return None
    step = float(np.median(np.diff(levels)))
    return step / float(np.median(levels)) * 100 if pair.crypto else step / pair.pip


def is_coarse(data, pair, limit=0.25):
    """True when prices move in steps too big for the bar size, so results are mostly rounding.

    Yahoo works EUR/USD and AUD/USD out from a rounded inverse rate, which gives steps of about 1.2 and 0.4 pips.
    """
    step, typical = price_step(data, pair), median_range(data, pair)
    return step is None or step > limit * typical


def range_by_hour(data, pair):
    """Median bar range for each hour of the day, New York time."""
    spread = data["High"] - data["Low"]
    spread = spread / data["Close"] * 100 if pair.crypto else spread / pair.pip
    return spread.groupby(data.index.hour).median()
