"""
Cross-venue market-data fallback
================================
Binance geo-blocks US datacenter IPs with HTTP 451 (GitHub Actions runners are
US-based), and rate-limits with HTTP 429. `shared/binance_api.py` already
rotates Binance mirrors, but every mirror can be blocked at once — which is how
`live_spike_trading` burned 15 runner-minutes on 57x HTTP 451 with zero prices.

This module answers the same questions from three non-Binance venues and
returns **Binance-shaped** payloads, so callers do not change:

    spot ticker 24h   -> {"symbol","lastPrice","openPrice","highPrice","lowPrice",
                          "volume","quoteVolume","priceChangePercent","closeTime"}
    spot klines       -> [[openTime,"open","high","low","close","volume",...], ...]
    futures premium   -> {"symbol","markPrice","indexPrice","lastFundingRate"}
    futures funding   -> [{"symbol","fundingTime","fundingRate","markPrice"}, ...]

Venue order: Coinbase -> OKX -> Bybit -> Kraken (spot). Coinbase first: Bybit 403 + Binance 451 on US GHA runners.
Every function returns None when all venues fail; nothing raises.
"""

from __future__ import annotations

import json
import os
import time
import urllib.parse
import urllib.request
from typing import Optional

TIMEOUT = float(os.environ.get("VENUE_FALLBACK_TIMEOUT", "8"))

# Venue that answered the most recent call (klines/funding payloads carry no
# venue field, so callers/log lines read it from here).
LAST_VENUE: str | None = None
_UA = {"User-Agent": "Mozilla/5.0 (compatible; venue-fallback/1.0)", "Accept": "application/json"}

# Binance interval -> per-venue interval token
_BYBIT_INTERVAL = {"1m": "1", "3m": "3", "5m": "5", "15m": "15", "30m": "30",
                   "1h": "60", "2h": "120", "4h": "240", "6h": "360", "12h": "720",
                   "1d": "D", "1w": "W", "1M": "M"}
_OKX_INTERVAL = {"1m": "1m", "3m": "3m", "5m": "5m", "15m": "15m", "30m": "30m",
                 "1h": "1H", "2h": "2H", "4h": "4H", "6h": "6H", "12h": "12H",
                 "1d": "1D", "1w": "1W"}
_COINBASE_GRAN = {"1m": 60, "5m": 300, "15m": 900, "1h": 3600, "6h": 21600, "1d": 86400}


def _get(url: str, params: Optional[dict] = None) -> Optional[object]:
    if params:
        url = url + "?" + urllib.parse.urlencode(params)
    try:
        req = urllib.request.Request(url, headers=_UA)
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            return json.loads(r.read().decode("utf-8", "replace"))
    except Exception:
        return None


def _split(symbol: str) -> tuple[str, str]:
    """BTCUSDT -> (BTC, USDT). Handles USDC/perp suffixes."""
    s = symbol.upper()
    for quote in ("USDT", "USDC", "BUSD", "USD", "EUR", "BTC", "ETH"):
        if s.endswith(quote) and len(s) > len(quote):
            return s[: -len(quote)], quote
    return s, "USDT"


def _f(v, default=0.0) -> float:
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


# ── spot ticker (24h) ───────────────────────────────────────────────────────

def _bybit_ticker(base: str, quote: str) -> Optional[dict]:
    sym = f"{base}{quote}"
    j = _get("https://api.bybit.com/v5/market/tickers", {"category": "spot", "symbol": sym})
    try:
        row = j["result"]["list"][0]
    except Exception:
        return None
    last = _f(row.get("lastPrice"))
    if last <= 0:
        return None
    prev = _f(row.get("prevPrice24h"), last)
    return {
        "symbol": sym, "lastPrice": str(last), "openPrice": str(prev),
        "highPrice": row.get("highPrice24h"), "lowPrice": row.get("lowPrice24h"),
        "volume": row.get("volume24h"), "quoteVolume": row.get("turnover24h"),
        "priceChangePercent": str(round(_f(row.get("price24hPcnt")) * 100, 4)),
        "closeTime": int(time.time() * 1000), "_source_venue": "bybit",
    }


def _okx_ticker(base: str, quote: str) -> Optional[dict]:
    inst = f"{base}-{quote}"
    j = _get("https://www.okx.com/api/v5/market/ticker", {"instId": inst})
    try:
        row = j["data"][0]
    except Exception:
        return None
    last, prev = _f(row.get("last")), _f(row.get("open24h"), _f(row.get("last")))
    if last <= 0:
        return None
    return {
        "symbol": f"{base}{quote}", "lastPrice": str(last), "openPrice": str(prev),
        "highPrice": row.get("high24h"), "lowPrice": row.get("low24h"),
        "volume": row.get("vol24h"), "quoteVolume": row.get("volCcy24h"),
        "priceChangePercent": str(round((last / prev - 1) * 100, 4)) if prev else "0",
        "closeTime": int(_f(row.get("ts"), time.time() * 1000)), "_source_venue": "okx",
    }


def _coinbase_ticker(base: str, quote: str) -> Optional[dict]:
    prod = f"{base}-{quote}"
    j = _get(f"https://api.exchange.coinbase.com/products/{prod}/stats")
    if not isinstance(j, dict):
        return None
    last, prev = _f(j.get("last")), _f(j.get("open"), _f(j.get("last")))
    if last <= 0:
        return None
    return {
        "symbol": f"{base}{quote}", "lastPrice": str(last), "openPrice": str(prev),
        "highPrice": str(j.get("high")), "lowPrice": str(j.get("low")),
        "volume": str(j.get("volume")), "quoteVolume": "0",
        "priceChangePercent": str(round((last / prev - 1) * 100, 4)) if prev else "0",
        "closeTime": int(time.time() * 1000), "_source_venue": "coinbase",
    }


def _kraken_ticker(base: str, quote: str) -> Optional[dict]:
    kbase = {"BTC": "XBT", "DOGE": "XDG"}.get(base, base)
    pair = f"{kbase}{quote}"
    j = _get("https://api.kraken.com/0/public/Ticker", {"pair": pair})
    try:
        row = next(iter(j["result"].values()))
    except Exception:
        return None
    last = _f(row["c"][0])
    prev = _f(row["o"])
    if last <= 0:
        return None
    return {
        "symbol": f"{base}{quote}", "lastPrice": str(last), "openPrice": str(prev),
        "highPrice": row["h"][1], "lowPrice": row["l"][1],
        "volume": row["v"][1], "quoteVolume": "0",
        "priceChangePercent": str(round((last / prev - 1) * 100, 4)) if prev else "0",
        "closeTime": int(time.time() * 1000), "_source_venue": "kraken",
    }


def spot_ticker(symbol: str) -> Optional[dict]:
    """24h ticker for e.g. BTCUSDT from the first venue that answers."""
    global LAST_VENUE
    base, quote = _split(symbol)
    for fn in (_coinbase_ticker, _okx_ticker, _bybit_ticker, _kraken_ticker):
        row = fn(base, quote)
        if row:
            LAST_VENUE = row.get("_source_venue")
            return row
    return None


# ── spot klines ─────────────────────────────────────────────────────────────

def _bybit_klines(base: str, quote: str, interval: str, limit: int) -> Optional[list]:
    j = _get("https://api.bybit.com/v5/market/kline", {
        "category": "spot", "symbol": f"{base}{quote}",
        "interval": _BYBIT_INTERVAL.get(interval, "1"), "limit": limit})
    try:
        rows = list(reversed(j["result"]["list"]))
    except Exception:
        return None
    if not rows:
        return None
    out = []
    for r in rows:
        t = int(_f(r[0]))
        out.append([t, r[1], r[2], r[3], r[4], r[5], t + 59999, "0", 0, "0", "0", "0"])
    return out


def _okx_klines(base: str, quote: str, interval: str, limit: int) -> Optional[list]:
    j = _get("https://www.okx.com/api/v5/market/candles", {
        "instId": f"{base}-{quote}", "bar": _OKX_INTERVAL.get(interval, "1m"),
        "limit": min(limit, 300)})
    try:
        rows = list(reversed(j["data"]))
    except Exception:
        return None
    if not rows:
        return None
    out = []
    for r in rows:  # [ts,o,h,l,c,vol,volCcy,volCcyQuote,confirm]
        t = int(_f(r[0]))
        out.append([t, r[1], r[2], r[3], r[4], r[5], t + 59999, r[7] if len(r) > 7 else "0",
                    0, "0", "0", "0"])
    return out


def _coinbase_klines(base: str, quote: str, interval: str, limit: int) -> Optional[list]:
    gran = _COINBASE_GRAN.get(interval)
    if not gran:
        return None
    quotes = [quote]
    if quote == "USDT":
        quotes.append("USD")
    j = None
    for q in quotes:
        j = _get(f"https://api.exchange.coinbase.com/products/{base}-{q}/candles",
                 {"granularity": gran})
        if isinstance(j, list) and j:
            break
    else:
        return None
    if not isinstance(j, list) or not j:
        return None
    out = []
    for r in sorted(j, key=lambda x: x[0])[-limit:]:  # [time,low,high,open,close,volume]
        t = int(r[0]) * 1000
        out.append([t, str(r[3]), str(r[2]), str(r[1]), str(r[4]), str(r[5]),
                    t + gran * 1000 - 1, "0", 0, "0", "0", "0"])
    return out


def spot_klines(symbol: str, interval: str = "1m", limit: int = 100) -> Optional[list]:
    """OHLCV candles in Binance klines shape."""
    global LAST_VENUE
    base, quote = _split(symbol)
    for name, fn in (("coinbase", _coinbase_klines), ("okx", _okx_klines), ("bybit", _bybit_klines)):
        rows = fn(base, quote, interval, limit)
        if rows:
            LAST_VENUE = name
            return rows
    return None


# ── futures: mark price + funding ───────────────────────────────────────────

def _bybit_premium(base: str, quote: str) -> Optional[dict]:
    j = _get("https://api.bybit.com/v5/market/tickers",
             {"category": "linear", "symbol": f"{base}{quote}"})
    try:
        row = j["result"]["list"][0]
    except Exception:
        return None
    mark = _f(row.get("markPrice"))
    if mark <= 0:
        return None
    return {"symbol": f"{base}{quote}", "markPrice": str(mark),
            "indexPrice": row.get("indexPrice", ""), "lastFundingRate": row.get("fundingRate", "0"),
            "nextFundingTime": int(_f(row.get("nextFundingTime"))), "_source_venue": "bybit"}


def _okx_premium(base: str, quote: str) -> Optional[dict]:
    inst = f"{base}-{quote}-SWAP"
    m = _get("https://www.okx.com/api/v5/public/mark-price", {"instId": inst})
    f = _get("https://www.okx.com/api/v5/public/funding-rate", {"instId": inst})
    try:
        mark = _f(m["data"][0]["markPx"])
    except Exception:
        return None
    if mark <= 0:
        return None
    rate = "0"
    try:
        rate = f["data"][0]["fundingRate"]
    except Exception:
        pass
    return {"symbol": f"{base}{quote}", "markPrice": str(mark), "indexPrice": "",
            "lastFundingRate": rate, "nextFundingTime": 0, "_source_venue": "okx"}


def futures_premium(symbol: str) -> Optional[dict]:
    """Mark/index price + last funding rate in Binance premiumIndex shape."""
    global LAST_VENUE
    base, quote = _split(symbol)
    for fn in (_bybit_premium, _okx_premium):
        row = fn(base, quote)
        if row:
            LAST_VENUE = row.get("_source_venue")
            return row
    return None


def _bybit_funding(base: str, quote: str, limit: int) -> Optional[list]:
    j = _get("https://api.bybit.com/v5/market/funding/history",
             {"category": "linear", "symbol": f"{base}{quote}", "limit": limit})
    try:
        rows = j["result"]["list"]
    except Exception:
        return None
    if not rows:
        return None
    return [{"symbol": f"{base}{quote}", "fundingTime": int(_f(r.get("fundingRateTimestamp"))),
             "fundingRate": r.get("fundingRate", "0"), "markPrice": "0"} for r in rows]


def _okx_funding(base: str, quote: str, limit: int) -> Optional[list]:
    j = _get("https://www.okx.com/api/v5/public/funding-rate-history",
             {"instId": f"{base}-{quote}-SWAP", "limit": min(limit, 100)})
    try:
        rows = j["data"]
    except Exception:
        return None
    if not rows:
        return None
    return [{"symbol": f"{base}{quote}", "fundingTime": int(_f(r.get("fundingTime"))),
             "fundingRate": r.get("fundingRate", "0"), "markPrice": "0"} for r in rows]


def futures_funding(symbol: str, limit: int = 30) -> Optional[list]:
    """Funding-rate history in Binance fundingRate shape (newest first)."""
    global LAST_VENUE
    base, quote = _split(symbol)
    for name, fn in (("bybit", _bybit_funding), ("okx", _okx_funding)):
        rows = fn(base, quote, limit)
        if rows:
            LAST_VENUE = name
            return rows
    return None


__all__ = ["spot_ticker", "spot_klines", "futures_premium", "futures_funding"]
