"""Tests for quotes.py with Yahoo replaced by a stub. Run: python tests/test_quotes.py (or pytest)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import quotes  # noqa: E402


def stub(monkey):
    """Clear the cache, answer requests from a list and control the clock. Returns (calls, clock)."""
    calls, clock = [], [1000.0]
    answers = list(monkey)

    def fetch(symbols):
        calls.append(symbols)
        answer = answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer

    quotes._quotes.clear()
    quotes._fetch = fetch
    quotes.time = type("Clock", (), {"monotonic": staticmethod(lambda: clock[0])})
    return calls, clock


GOOD, DOWN = {"KO": {"regularMarketPrice": 94.0}}, RuntimeError("401")


def test_retries_once():
    calls, _ = stub([DOWN, GOOD])
    assert quotes.fetch_quotes(["ko"]) == GOOD and len(calls) == 2


def test_keeps_last_price_then_drops_it():
    calls, clock = stub([GOOD, DOWN, DOWN, DOWN, DOWN])
    quotes.fetch_quotes(["KO"])
    clock[0] += 61
    assert quotes.fetch_quotes(["KO"]) == GOOD
    clock[0] += 601
    assert quotes.fetch_quotes(["KO"]) == {} and len(calls) == 5


def test_failure_is_not_hammered():
    calls, _ = stub([DOWN, DOWN])
    assert quotes.fetch_quotes(["KO"]) == {} and quotes.fetch_quotes(["KO"]) == {} and len(calls) == 2


def test_unknown_symbol_is_not_retried():
    calls, _ = stub([{}])
    assert quotes.fetch_quotes(["ZZZZ"]) == {} and len(calls) == 1


if __name__ == "__main__":
    tests = [(name, fn) for name, fn in list(globals().items()) if name.startswith("test_")]
    for name, fn in tests:
        fn()
        print("ok", name)
    print(f"{len(tests)} tests passed")
