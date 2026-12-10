"""
Keyless equity data (CNBC quotes + Nasdaq analyst consensus)
===========================================================
Yahoo's quoteSummary endpoint now answers `401 Unauthorized` to anonymous
callers, which killed yfinance's `.info` payload — the analyst/fundamentals
block `picks_now_professional.py` reads (recommendationMean, targetMeanPrice,
marketCap, forwardPE, ...). Every equity pick therefore lost its analyst input
silently, and the 211 `quoteSummary 404` lines in the run logs became 401s.

Two keyless replacements, both verified live 2026-12-10:

  CNBC  quote.cnbc.com/quote-html-webservice/restQuote/...  (~85 ms for 10 symbols)
        US equities, TSX (.TO), indices (.SPX), mutual funds, crypto (BTC=),
        pre/post-market via `curmktstatus`.
  Nasdaq api.nasdaq.com/api/...  (~2 s per symbol)
        analyst consensus target + rating counts, quote summary (market cap,
        PE, sector), earnings surprise.

Neither needs a key, a cookie, or a crumb. Both return {} / None on failure and
never raise, so callers keep their existing fallback behaviour.

Yahoo-scale mapping (documented so nobody mistakes the derivation for reported data):
  recommendationKey        <- consensus string from the buy/hold/sell counts
  recommendationMean       <- (buy*1 + hold*3 + sell*5) / total, i.e. Yahoo's 1-5 scale
  targetMeanPrice/High/Low <- Nasdaq consensusOverview price targets
  numberOfAnalystOpinions  <- buy + hold + sell
  marketCap, forwardPE, sector, industry <- Nasdaq quote summary
  Fields Yahoo reported but Nasdaq does not (pegRatio, returnOnEquity,
  earningsQuarterlyGrowth, dividendYield) are left unset rather than guessed.
"""

from __future__ import annotations

import json
import os
import threading
import time
import urllib.parse
import urllib.request
from typing import Iterable, Optional

_UA = {
    "User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                   "(KHTML, like Gecko) Chrome/131.0 Safari/537.36"),
    "Accept": "application/json, text/plain, */*",
}
CNBC_URL = ("https://quote.cnbc.com/quote-html-webservice/restQuote/symbolType/symbol"
            "?symbols={symbols}&requestMethod=itv&noform=1&partnerId=2&fund=1&exthrs=1&output=json")
NASDAQ = "https://api.nasdaq.com/api"

# Per-process budget so a large universe cannot blow the workflow's runtime.
_TIME_BUDGET_S = float(os.environ.get("KEYLESS_EQUITY_BUDGET_S", "240"))
_deadline = time.time() + _TIME_BUDGET_S
_cache: dict[str, dict] = {}
_lock = threading.Lock()


def _budget_left() -> bool:
    return time.time() < _deadline


def _get(url: str, timeout: float = 10) -> Optional[object]:
    try:
        req = urllib.request.Request(url, headers=_UA)
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8", "replace"))
    except Exception:
        return None


def _num(v) -> Optional[float]:
    """Parse '48,211.04', '$349.04 * 2', '1.23%' or None."""
    if v is None:
        return None
    s = str(v).strip().replace(",", "").replace("%", "").replace("$", "")
    s = s.split("*")[0].strip()
    if not s or s.upper() in ("UNCH", "N/A", "--", ""):
        return None
    try:
        return float(s)
    except ValueError:
        return None


# ── CNBC ────────────────────────────────────────────────────────────────────

def cnbc_quotes(symbols: Iterable[str], timeout: float = 10) -> dict[str, dict]:
    """Batch last price for many symbols in one request.

    Returns {symbol: {"last","change","change_pct","prev_close","market_status",
    "as_of","name","source"}}. Symbols CNBC does not know are omitted.
    """
    syms = [s.strip().upper() for s in symbols if s and s.strip()]
    out: dict[str, dict] = {}
    if not syms or not _budget_left():
        return out
    # CNBC accepts a pipe-separated list; keep the URL bounded.
    for i in range(0, len(syms), 40):
        chunk = syms[i:i + 40]
        encoded = urllib.parse.quote("|".join(chunk), safe="")
        j = _get(CNBC_URL.format(symbols=encoded), timeout=timeout)
        rows = ((j or {}).get("FormattedQuoteResult") or {}).get("FormattedQuote") or []
        if isinstance(rows, dict):
            rows = [rows]
        for row in rows:
            sym = str(row.get("symbol", "")).upper()
            if not sym or str(row.get("code", "0")) != "0":
                continue
            last = _num(row.get("last"))
            if last is None:
                continue
            out[sym] = {
                "last": last,
                "change": _num(row.get("change")),
                "change_pct": _num(row.get("change_pct")),
                "prev_close": _num(row.get("previous_day_closing")),
                "market_status": row.get("curmktstatus"),
                "as_of": row.get("last_time"),
                "name": row.get("name"),
                "source": "cnbc",
            }
    return out


def cnbc_quote(symbol: str) -> Optional[dict]:
    return cnbc_quotes([symbol]).get(symbol.strip().upper())


# ── Nasdaq analyst consensus ────────────────────────────────────────────────

def _consensus_key(buy: int, hold: int, sell: int) -> tuple[Optional[str], Optional[float], int]:
    total = buy + hold + sell
    if total <= 0:
        return None, None, 0
    mean = (buy * 1 + hold * 3 + sell * 5) / total
    if mean <= 1.5:
        key = "strong_buy"
    elif mean <= 2.5:
        key = "buy"
    elif mean <= 3.5:
        key = "hold"
    elif mean <= 4.5:
        key = "sell"
    else:
        key = "strong_sell"
    return key, round(mean, 2), total


def nasdaq_analyst_info(symbol: str, timeout: float = 10) -> dict:
    """Analyst consensus + quote summary shaped like yfinance `.info`.

    Returns {} when Nasdaq has nothing (unknown ticker, non-US listing, budget spent).
    """
    sym = (symbol or "").strip().upper()
    if not sym or not _budget_left():
        return {}
    with _lock:
        if sym in _cache:
            return dict(_cache[sym])

    info: dict = {"source": "nasdaq"}
    target = _get(f"{NASDAQ}/analyst/{sym}/targetprice", timeout)
    data = (target or {}).get("data") or {}
    cons = data.get("consensusOverview") or {}
    if cons:
        buy = int(_num(cons.get("buy")) or 0)
        hold = int(_num(cons.get("hold")) or 0)
        sell = int(_num(cons.get("sell")) or 0)
        key, mean, total = _consensus_key(buy, hold, sell)
        info.update({
            "recommendationKey": key,
            "recommendationMean": mean,
            "numberOfAnalystOpinions": total or None,
            "targetMeanPrice": _num(cons.get("priceTarget")),
            "targetHighPrice": _num(cons.get("highPriceTarget")),
            "targetLowPrice": _num(cons.get("lowPriceTarget")),
        })

    if not info.get("recommendationKey"):
        ratings = _get(f"{NASDAQ}/analyst/{sym}/ratings", timeout)
        rd = (ratings or {}).get("data") or {}
        mean_type = str(rd.get("meanRatingType") or "").lower().replace(" ", "_")
        if mean_type in ("strong_buy", "buy", "hold", "sell", "strong_sell", "underperform", "outperform"):
            info["recommendationKey"] = mean_type
            info["recommendationMean"] = {
                "strong_buy": 1.0, "buy": 2.0, "hold": 3.0,
                "sell": 4.0, "strong_sell": 5.0,
                "outperform": 2.0, "underperform": 4.0,
            }[mean_type]

    summary = _get(f"{NASDAQ}/quote/{sym}/summary?assetclass=stocks", timeout)
    sd = ((summary or {}).get("data") or {}).get("summaryData") or {}
    for nasdaq_key, our_key in (("MarketCap", "marketCap"),
                                ("Forward P/E", "forwardPE"),
                                ("Sector", "sector"),
                                ("Industry", "industry"),
                                ("PreviousClose", "previousClose"),
                                ("FiftTwoWeekHighLow", "fiftyTwoWeekRange")):
        cell = sd.get(nasdaq_key) or {}
        val = cell.get("value") if isinstance(cell, dict) else None
        if val in (None, "", "N/A", "--"):
            continue
        info[our_key] = _num(val) if our_key in ("marketCap", "forwardPE", "previousClose") else val

    usable = any(info.get(k) is not None for k in
                 ("recommendationMean", "targetMeanPrice", "marketCap", "forwardPE"))
    if not usable:
        info = {}

    with _lock:
        _cache[sym] = dict(info)
    return info


def reset_budget(seconds: float | None = None) -> None:
    """Test helper: restart the time budget (and drop the cache)."""
    global _deadline
    _deadline = time.time() + (seconds if seconds is not None else _TIME_BUDGET_S)
    _cache.clear()


__all__ = ["cnbc_quotes", "cnbc_quote", "nasdaq_analyst_info", "reset_budget"]
