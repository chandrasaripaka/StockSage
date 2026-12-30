"""Batched, cached Yahoo Finance quotes.

yfinance's Ticker.info makes two requests per symbol, which is slow for pages
showing many symbols and quickly hits Yahoo's rate limit. Yahoo's quote endpoint
accepts many symbols at once, so fetch in batches and reuse results briefly.
"""
import logging
import threading
import time

import yfinance as yf
from yfinance.data import YfData

logger = logging.getLogger('quotes')

QUOTE_URL = "https://query1.finance.yahoo.com/v7/finance/quote"
QUOTE_TTL = 60          # seconds a price is reused
FAILURE_TTL = 15        # seconds before retrying a failed or unknown symbol
STALE_TTL = 600         # seconds an older price may stand in when Yahoo is failing
PROFILE_TTL = 24 * 3600  # sector, industry and beta rarely change
REQUEST_TIMEOUT = 10

# Ticker.info names for fields the quote endpoint calls something else
FIELD_ALIASES = {
    'previousClose': 'regularMarketPreviousClose',
    'volume': 'regularMarketVolume',
    'averageVolume': 'averageDailyVolume3Month',
    'dayLow': 'regularMarketDayLow',
    'dayHigh': 'regularMarketDayHigh',
}

_lock = threading.Lock()
_quotes = {}    # symbol -> (expires_at, quote dict or None, fetched_at)
_profiles = {}  # symbol -> (expires_at, info dict)


def _normalize(symbol):
    return symbol.strip().upper()


def _fetch(symbols):
    response = YfData(session=None).get_raw_json(
        QUOTE_URL,
        params={'symbols': ','.join(symbols), 'formatted': 'false'},
        timeout=REQUEST_TIMEOUT,
    )
    quotes = {}
    for raw in response['quoteResponse']['result']:
        quote = {k: v for k, v in raw.items() if v is not None}
        for alias, source in FIELD_ALIASES.items():
            if source in quote:
                quote.setdefault(alias, quote[source])
        quotes[raw['symbol'].upper()] = quote
    return quotes


def fetch_quotes(symbols):
    """Return {symbol: quote} using at most one request. Unavailable symbols are omitted."""
    wanted = list(dict.fromkeys(_normalize(s) for s in symbols if s and s.strip()))
    # Holding the lock while fetching stops concurrent sessions duplicating requests
    with _lock:
        now = time.monotonic()
        missing = [s for s in wanted if s not in _quotes or _quotes[s][0] <= now]
        if missing:
            fetched = None
            for attempt in (1, 2):  # Yahoo sometimes drops a session; the second try gets a new one
                try:
                    fetched = _fetch(missing)
                    break
                except Exception as e:
                    logger.warning(f"Quote request failed for {missing} (attempt {attempt}): {e}")
            now = time.monotonic()
            for s in missing:
                if fetched is None:
                    _, quote, fetched_at = _quotes.get(s, (0, None, 0))
                    if quote and now - fetched_at > STALE_TTL:
                        quote = None
                    _quotes[s] = (now + FAILURE_TTL, quote, fetched_at)
                else:
                    quote = fetched.get(s)
                    _quotes[s] = (now + (QUOTE_TTL if quote else FAILURE_TTL), quote, now)
        return {s: dict(_quotes[s][1]) for s in wanted if _quotes[s][1]}


def fetch_quote(symbol):
    """Return one quote, or raise LookupError if it is unavailable."""
    quote = fetch_quotes([symbol]).get(_normalize(symbol))
    if quote is None:
        raise LookupError(f"No quote available for {symbol}")
    return quote


def fetch_quote_with_profile(symbol):
    """Return a quote plus the slower company fields (sector, industry, beta)."""
    quote = fetch_quote(symbol)
    key = _normalize(symbol)
    expires_at, profile = _profiles.get(key, (0, {}))
    if expires_at <= time.monotonic():
        try:
            profile, ttl = yf.Ticker(key).info or {}, PROFILE_TTL
        except Exception as e:
            logger.warning(f"Company profile unavailable for {key}: {e}")
            ttl = FAILURE_TTL  # keep any older profile and retry soon
        _profiles[key] = (time.monotonic() + ttl, profile)
    return {**profile, **quote}
