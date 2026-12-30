"""Tests for tradecopy/pairs.py on hand-made bars. Run: python tests/test_pairs.py (or pytest)."""
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tradecopy import pairs as fx  # noqa: E402

PAIR = {p.label: p for p in fx.FOREX + fx.CRYPTO}
EURUSD, USDJPY, BTC = PAIR["EUR/USD"], PAIR["USD/JPY"], PAIR["BTC/USD"]
P = 0.0001


def close_to(a, b, tolerance=1e-6):
    assert abs(a - b) <= tolerance, f"{a} != {b}"


def frame(rows, start="2026-06-02 10:00", freq="5min"):
    """rows: (open, high, low, close) as pips away from 1.1000."""
    values = 1.1 + np.array(rows, dtype=float) * P
    return pd.DataFrame(values, columns=["Open", "High", "Low", "Close"],
                        index=pd.date_range(start, periods=len(rows), freq=freq))


# Twenty bars with a 10 pip range give an ATR of 10 pips. With stop_atr=1 and target_multiple=2,
# a long entered at 0 has its stop at -10 and target at +20.
QUIET = [(0, 5, -5, 0)] * 20
SIGNAL_AT = 19


def trade(after, side=1, pair=EURUSD, start="2026-06-02 08:00", signal_at=SIGNAL_AT, **settings):
    data = frame(QUIET + after, start)
    signals = np.zeros(len(data), dtype=int)
    signals[signal_at] = side
    options = dict(cost=0.0, stop_atr=1.0, target_multiple=2.0, atr_period=14)
    options.update(settings)
    equity, trades = fx.backtest(data, signals, pair, **options)
    return data, equity, trades


def test_enters_at_next_open():
    data, _, trades = trade([(3, 4, 2, 3), (3, 4, 2, 3)])
    t = trades.iloc[0]
    assert t["entry_i"] == 20 and t["entry_time"] == data.index[20] and t["signal_time"] == data.index[19]
    close_to(t["entry"], 1.1 + 3 * P)


def test_long_and_short_profit_and_loss_signs():
    up, down = [(0, 25, -1, 22)], [(0, 1, -25, -22)]
    for side, path, sign, reason in ((1, up, 1, "Target"), (-1, down, 1, "Target"), (1, down, -1, "Stop"), (-1, up, -1, "Stop")):
        _, equity, trades = trade(path, side)
        t = trades.iloc[0]
        assert t["reason"] == reason and t["side"] == ("Long" if side == 1 else "Short")
        assert np.sign(t["gross"]) == sign and np.sign(t["pnl"]) == sign and np.sign(equity.iloc[-1] - 10_000) == sign
        close_to(t["gross"], 20 if sign == 1 else -10)


def test_stop_counts_first_when_both_touched():
    for side in (1, -1):
        _, _, trades = trade([(0, 25, -25, 0)], side)
        assert trades.iloc[0]["reason"] == "Stop"
        close_to(trades.iloc[0]["gross"], -10)


def test_gap_through_stop_fills_at_open():
    for side in (1, -1):
        _, _, trades = trade([(0, 2, -2, 0), (-30 * side, -28 * side if side == 1 else 32, -32 if side == 1 else 28, -30 * side)], side)
        t = trades.iloc[0]
        assert t["reason"] == "Stop (gap)"
        close_to(t["gross"], -30)


def test_time_stop():
    _, _, trades = trade([(0, 2, -2, 1)] * 6, max_bars=3)
    t = trades.iloc[0]
    assert t["reason"] == "Time" and t["bars"] == 3 and t["exit_i"] == 22


def test_end_of_data():
    _, _, trades = trade([(0, 2, -2, 1)] * 3)
    assert trades.iloc[0]["reason"] == "End of data"


def test_spread_reduces_both_directions():
    for side, path in ((1, [(0, 25, -1, 22)]), (-1, [(0, 1, -25, -22)])):
        _, free, _ = trade(path, side)
        _, paid, trades = trade(path, side, cost=1.5, slippage=0.5)
        t = trades.iloc[0]
        close_to(t["cost"], 2.0)
        close_to(t["net"], t["gross"] - 2.0)
        assert paid.iloc[-1] < free.iloc[-1]
        close_to(t["cost_money"], free.iloc[-1] - paid.iloc[-1], 1e-6)


def test_sizing_risks_the_chosen_share_and_respects_leverage_cap():
    loss = [(0, 1, -15, -12)]
    _, equity, trades = trade(loss, risk_pct=0.05, max_leverage=30)
    close_to(equity.iloc[-1], 10_000 * (1 - 0.0005), 1e-6)          # stopped: loses exactly the risked share
    close_to(trades.iloc[0]["leverage"], 0.0005 * 1.1 / (10 * P), 1e-9)
    _, capped, trades = trade(loss, risk_pct=5, max_leverage=30)
    close_to(trades.iloc[0]["leverage"], 30)
    close_to(capped.iloc[-1], 10_000 * (1 - 30 * 10 * P / 1.1), 1e-6)


def test_jpy_pip_size():
    assert EURUSD.pip == 0.0001 and USDJPY.pip == 0.01 and PAIR["EUR/JPY"].pip == 0.01
    assert BTC.pip is None and BTC.unit == "%"
    data = pd.DataFrame([(150.0, 150.05, 149.95, 150.0)] * 30, columns=["Open", "High", "Low", "Close"],
                        index=pd.date_range("2026-06-02 08:00", periods=30, freq="5min"))
    close_to(fx.median_range(data, USDJPY), 10.0)
    signals = np.zeros(30, dtype=int)
    signals[20] = 1
    _, trades = fx.backtest(data, signals, USDJPY, cost=1.0)
    close_to(trades.iloc[0]["cost"], 1.0)


def test_crypto_cost_is_percent():
    _, _, trades = trade([(0, 2, -2, 0)], pair=BTC, cost=0.1)
    close_to(trades.iloc[0]["cost"], 0.1)
    close_to(trades.iloc[0]["net"], -0.1)


def test_london_time_follows_clock_changes():
    ny = pd.DatetimeIndex(["2026-07-01 03:00", "2026-01-15 03:00", "2026-03-10 03:00", "2026-10-27 03:00"])
    # summer and winter are 5 hours apart; between the two countries' changes they are 4
    assert list(fx.london_time(ny).strftime("%H:%M")) == ["08:00", "08:00", "07:00", "07:00"]
    repeated = pd.DatetimeIndex(["2026-11-01 01:00", "2026-11-01 01:00"])
    assert list(fx.london_time(repeated).strftime("%H:%M")) == ["05:00", "06:00"]


def breakout_day(date):
    """A New York frame covering one London day: flat range, then a break at 08:30 and another at 09:30 London."""
    london = pd.date_range(f"{date} 00:00", f"{date} 12:00", freq="30min", tz=fx.LONDON)
    index = london.tz_convert(fx.NEW_YORK).tz_localize(None)
    close = np.full(len(index), 1.1)
    close[london.get_indexer([pd.Timestamp(f"{date} 08:30", tz=fx.LONDON)])[0]:] = 1.101
    close[london.get_indexer([pd.Timestamp(f"{date} 09:30", tz=fx.LONDON)])[0]:] = 1.098
    return pd.DataFrame({"Open": close, "High": close + P, "Low": close - P, "Close": close}, index=index)


def test_breakout_summer_and_winter_and_one_a_day():
    for date, ny_time in (("2026-07-01", "03:30"), ("2026-01-14", "03:30"), ("2026-03-11", "04:30")):
        data = breakout_day(date)
        signals = fx.london_breakout(data)
        hits = signals[signals != 0]
        assert len(hits) == 1 and hits.iloc[0] == 1, hits
        assert hits.index[0].strftime("%H:%M") == ny_time
    two = pd.concat([breakout_day("2026-07-01"), breakout_day("2026-07-02")])
    assert (fx.london_breakout(two) != 0).sum() == 2


def test_no_breakout_outside_window():
    data = breakout_day("2026-07-01")
    data.loc[:, ["Open", "High", "Low", "Close"]] = 1.1
    late = fx.london_time(data.index).hour >= 11
    data.loc[late, ["Open", "High", "Low", "Close"]] = 1.11
    assert not (fx.london_breakout(data) != 0).any()


def random_bars(n=3000, seed=7):
    rng = np.random.default_rng(seed)
    close = 1.1 + np.cumsum(rng.normal(0, 3 * P, n))
    opened = np.append(1.1, close[:-1])
    index = pd.date_range("2026-06-01 00:00", periods=n, freq="5min")
    return pd.DataFrame({"Open": opened, "High": np.maximum(opened, close) + rng.random(n) * 2 * P,
                         "Low": np.minimum(opened, close) - rng.random(n) * 2 * P, "Close": close}, index=index)


def test_no_lookahead():
    data = random_bars()
    for name, setup in fx.STRATEGIES.items():
        full = setup(data)
        assert (full == 1).any() and (full == -1).any(), f"{name} gives no signals to check"
        for cut in [60, 500, 1111, 2000, 2999] + list(np.flatnonzero(full)[:40] + 1):
            pd.testing.assert_series_equal(setup(data.iloc[:cut]), full.iloc[:cut], check_names=False)


def test_one_position_at_a_time():
    data = random_bars()
    _, trades = fx.backtest(data, fx.trend_pullback(data), EURUSD)
    assert len(trades) > 10
    assert (trades["entry_i"].to_numpy()[1:] > trades["exit_i"].to_numpy()[:-1]).all()


def test_no_weekend_holding():
    # Friday 2026-06-05 into Sunday evening, as Yahoo delivers it
    friday = pd.date_range("2026-06-05 08:00", "2026-06-05 17:25", freq="5min")
    sunday = pd.date_range("2026-06-07 17:00", "2026-06-07 19:00", freq="5min")
    index = friday.append(sunday)
    data = pd.DataFrame([(1.1, 1.1005, 1.0995, 1.1)] * len(index), columns=["Open", "High", "Low", "Close"], index=index)
    signals = np.ones(len(data), dtype=int)
    _, trades = fx.backtest(data, signals, EURUSD, cost=0, stop_atr=5, max_bars=10_000)
    assert len(trades) >= 2 and trades.iloc[0]["reason"] == "Weekend"
    assert trades.iloc[0]["exit_time"] == pd.Timestamp("2026-06-05 16:25")
    for t in trades.itertuples():
        assert t.entry_time.date() == t.exit_time.date()
        assert not (t.entry_time.dayofweek == 4 and t.entry_time.strftime("%H:%M") >= "16:30")
        assert not ("16:30" <= t.entry_time.strftime("%H:%M") < "17:30")
    _, crypto = fx.backtest(data, signals, BTC, cost=0, stop_atr=5, max_bars=10_000)
    assert len(crypto) == 1 and crypto.iloc[0]["reason"] == "End of data"


def test_session_filter():
    index = pd.DatetimeIndex(["2026-06-02 03:00", "2026-06-02 09:00", "2026-06-02 14:00", "2026-06-02 20:00"])
    assert fx.in_session(index, "London").tolist() == [True, True, False, False]
    assert fx.in_session(index, "New York").tolist() == [False, True, True, False]
    assert fx.in_session(index, "London-New York overlap").tolist() == [False, True, False, False]
    _, _, trades = trade([(0, 2, -2, 0)] * 3, start="2026-06-02 18:00", session="New York")
    assert trades.empty


def test_break_even_and_summary():
    close_to(fx.break_even(5, 5, 1), 0.6)
    close_to(fx.break_even(10, 5, 0), 1 / 3)
    assert fx.break_even(1, 5, 2) > 1
    data = random_bars()
    equity, trades = fx.backtest(data, fx.range_fade(data), EURUSD)
    figures = fx.summarise(equity, trades)
    close_to(figures["avg_net"], figures["avg_gross"] - figures["avg_cost"], 1e-9)
    close_to(figures["net_return"], (equity.iloc[-1] / 10_000 - 1) * 100)
    first, second = [part for _, part in fx.halves(equity, trades)]
    assert first["trades"] + second["trades"] == figures["trades"]
    together = (1 + first["net_return"] / 100) * (1 + second["net_return"] / 100) - 1
    close_to(together * 100, figures["net_return"], 1e-6)
    empty_equity, none = fx.backtest(data, np.zeros(len(data)), EURUSD)
    assert fx.summarise(empty_equity, none)["trades"] == 0 and fx.halves(empty_equity, none)[0][1]["trades"] == 0


def test_coarse_prices():
    walk = np.random.default_rng(1).normal(0, 0.8, 400).cumsum()
    fine = frame([(p, p + 1, p - 1, p) for p in walk])
    rounded = np.round(walk / 1.5) * 1.5
    coarse = frame([(p, p + 0.75, p - 0.75, p) for p in rounded])
    assert not fx.is_coarse(fine, EURUSD) and fx.is_coarse(coarse, EURUSD)
    close_to(fx.price_step(coarse, EURUSD), 1.5, 0.01)


if __name__ == "__main__":
    tests = [(name, fn) for name, fn in list(globals().items()) if name.startswith("test_")]
    for name, fn in tests:
        fn()
        print("ok", name)
    print(f"{len(tests)} tests passed")
