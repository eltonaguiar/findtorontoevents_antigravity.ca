"""
Coinalyze / Binance Derivatives Client
=======================================
Free open interest, funding rate, and long/short ratio data.
Primary source: Binance Futures public API (no key required).

Usage:
    from alpha_engine.coinalyze_client import get_derivatives_snapshot
    snap = get_derivatives_snapshot("BTCUSDT")
"""

import time
import logging
import requests

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
BINANCE_FAPI = "https://fapi.binance.com"
BINANCE_FAPI_MIRRORS = [
    "https://fapi.binance.com",
    "https://fapi1.binance.com",
    "https://fapi2.binance.com",
]
# Bybit v5 derivatives endpoints are not geo-blocked from US runners and carry
# the same open interest / funding / long-short data, so they are the fallback.
BYBIT_BASE = "https://api.bybit.com"
REQUEST_TIMEOUT = 5  # seconds
CACHE_TTL = 300  # 5 minutes
_MIN_REQUEST_INTERVAL = 0.1  # 10 req/s max

# ---------------------------------------------------------------------------
# Internal state
# ---------------------------------------------------------------------------
_cache: dict = {}  # key -> (timestamp, value)
_last_request_ts: float = 0.0

# Set once fapi answers 451. All fapi hosts are the same geo-blocked cluster, so
# re-testing them per symbol only wasted ~470 requests per alpha-engine-fast run
# (run 47764372926, 2026-12-07: 220x openInterest + 220x openInterestHist +
# 16x fundingRate + 16x long/short, all HTTP 451). After the first 451 every
# call goes straight to Bybit for the rest of the process.
_FAPI_GEOBLOCKED = False

# Bybit is the only fallback, and it is NOT reachable from GitHub Actions either:
# api.bybit.com sits behind Cloudflare and answers **HTTP 403** to hosted-runner
# IPs. alpha-engine-fast run 47769189578 (2026-12-07) logged 259 x
# "Bybit API error /v5/market/open-interest: 403" with zero successes — one
# doomed request per symbol per endpoint, which also burned the snapshot budget.
# Same treatment as fapi: probe once, then stop trying for the rest of the run.
_BYBIT_UNAVAILABLE = False


def _rate_limit():
    """Enforce max 10 requests/second."""
    global _last_request_ts
    now = time.time()
    elapsed = now - _last_request_ts
    if elapsed < _MIN_REQUEST_INTERVAL:
        time.sleep(_MIN_REQUEST_INTERVAL - elapsed)
    _last_request_ts = time.time()


def _get_cached(key: str):
    """Return cached value if still fresh, else None."""
    if key in _cache:
        ts, val = _cache[key]
        if time.time() - ts < CACHE_TTL:
            return val
    return None


def _set_cached(key: str, val):
    _cache[key] = (time.time(), val)


def _binance_get(path: str, params: dict | None = None) -> dict | list | None:
    """GET from Binance Futures API with rate limiting and error handling.

    Returns None as soon as fapi is known (or found) to be geo-blocked, so the
    caller can fall back to Bybit instead of retrying a host that cannot answer.
    """
    global _FAPI_GEOBLOCKED
    if _FAPI_GEOBLOCKED:
        return None

    last_error = None
    for base in BINANCE_FAPI_MIRRORS:
        _rate_limit()
        try:
            resp = requests.get(f"{base}{path}", params=params, timeout=REQUEST_TIMEOUT)
        except Exception as e:  # noqa: BLE001 - try the next mirror
            last_error = e
            continue
        if resp.status_code == 451:
            _FAPI_GEOBLOCKED = True
            logger.warning(
                "Binance Futures geo-blocked (HTTP 451) on %s — using Bybit for "
                "the rest of this run",
                path,
            )
            return None
        try:
            resp.raise_for_status()
            return resp.json()
        except Exception as e:  # noqa: BLE001
            last_error = e
            continue

    if last_error is not None:
        logger.warning("Binance API error %s: %s", path, last_error)
    return None


def _bybit_get(path: str, params: dict | None = None) -> dict | list | None:
    """GET from Bybit v5 public API. Returns the `result` payload or None.

    Returns None immediately once Bybit is known to be blocked from this host,
    so a Cloudflare 403 costs one request per process instead of ~260.
    """
    global _BYBIT_UNAVAILABLE
    if _BYBIT_UNAVAILABLE:
        return None

    _rate_limit()
    try:
        resp = requests.get(
            f"{BYBIT_BASE}{path}", params=params, timeout=REQUEST_TIMEOUT
        )
        if resp.status_code in (401, 403, 451):
            _BYBIT_UNAVAILABLE = True
            logger.warning(
                "Bybit unreachable from this host (HTTP %s) on %s — no derivatives "
                "fallback for the rest of this run (set COINALYZE_API_KEY to get "
                "open interest / funding off a non-IP-blocked source)",
                resp.status_code,
                path,
            )
            return None
        resp.raise_for_status()
        payload = resp.json()
    except Exception as e:
        logger.warning("Bybit API error %s: %s", path, e)
        return None
    if not isinstance(payload, dict) or payload.get("retCode") != 0:
        return None
    return payload.get("result")


def _bybit_mark_price(symbol: str) -> float:
    """Mark price for a linear symbol, 0.0 if unavailable."""
    result = _bybit_get(
        "/v5/market/tickers", {"category": "linear", "symbol": symbol}
    )
    if not result:
        return 0.0
    tickers = result.get("list") or []
    if not tickers:
        return 0.0
    try:
        return float(tickers[0].get("markPrice") or 0)
    except (TypeError, ValueError):
        return 0.0


def _bybit_open_interest(symbol: str) -> dict | None:
    """Current OI + ~24h change from Bybit linear.

    Bybit reports open interest in contracts (base units for USDT perps), so
    the USD value is contracts x mark price.
    """
    hist = _bybit_get(
        "/v5/market/open-interest",
        {
            "category": "linear",
            "symbol": symbol,
            "intervalTime": "1h",
            "limit": 25,
        },
    )
    if not hist:
        return None
    rows = hist.get("list") or []
    if not rows:
        return None

    try:
        # Bybit returns newest first.
        latest_oi = float(rows[0].get("openInterest") or 0)
        oldest_oi = float(rows[-1].get("openInterest") or 0)
    except (TypeError, ValueError):
        return None

    mark = _bybit_mark_price(symbol)
    change = 0.0
    if oldest_oi > 0:
        change = round((latest_oi - oldest_oi) / oldest_oi * 100, 2)

    return {
        "oi": latest_oi,
        "oi_usd": latest_oi * mark,
        "oi_change_24h": change,
    }


def _bybit_funding_rate(symbol: str) -> dict | None:
    """Most recent funding rate from Bybit linear."""
    result = _bybit_get(
        "/v5/market/funding/history",
        {"category": "linear", "symbol": symbol, "limit": 1},
    )
    if not result:
        return None
    rows = result.get("list") or []
    if not rows:
        return None
    try:
        return {
            "funding_rate": float(rows[0].get("fundingRate") or 0),
            "funding_time": int(rows[0].get("fundingRateTimestamp") or 0),
        }
    except (TypeError, ValueError):
        return None


def _bybit_long_short_ratio(symbol: str) -> dict | None:
    """Global long/short account ratio from Bybit linear."""
    result = _bybit_get(
        "/v5/market/account-ratio",
        {"category": "linear", "symbol": symbol, "period": "1h", "limit": 1},
    )
    if not result:
        return None
    rows = result.get("list") or []
    if not rows:
        return None
    try:
        buy = float(rows[0].get("buyRatio") or 0)
        sell = float(rows[0].get("sellRatio") or 0)
    except (TypeError, ValueError):
        return None
    if sell <= 0:
        return None
    return {
        "long_short_ratio": round(buy / sell, 4),
        "long_account": buy,
        "short_account": sell,
    }


# ---------------------------------------------------------------------------
# OKX v5 -- third source
# ---------------------------------------------------------------------------
# Binance Futures answers HTTP 451 and Bybit answers HTTP 403 (Cloudflare) to
# GitHub-hosted runner IPs, so on CI the two sources above both degrade to the
# neutral defaults: oi=0, funding_time=0, long_short_ratio=1.0. Those defaults
# are indistinguishable from a flat market, so every strategy consuming the
# snapshot silently traded on placeholders while the job reported SUCCESS.
# OKX's public market-data endpoints are reachable from those IPs and already
# serve this repo's copy-trader pipeline, so they become the last resort.
# Same one-probe breaker discipline as the hosts above: one 401/403/451 and the
# host is skipped for the rest of the process instead of once per symbol.
OKX_HOSTS = [
    "https://www.okx.com",
    # 2026-12-10: aws.okx.com dropped - it returns NXDOMAIN from public resolvers,
    # so it could never serve a failover. www.okx.com answers (172.64.144.82).
]
_OKX_UNAVAILABLE = False


def _okx_inst_id(symbol: str) -> str | None:
    """Map a Binance-style perp symbol to OKX's swap instrument id.

    BTCUSDT -> BTC-USDT-SWAP. OKX lists some assets only against USDC and
    answers an unknown id with an empty `data` list, which the helpers below
    treat as "no data" rather than an error.
    """
    symbol = symbol.upper()
    if not symbol.endswith("USDT") or len(symbol) <= 4:
        return None
    return f"{symbol[:-4]}-USDT-SWAP"


def _okx_get(path: str, params: dict | None = None) -> list | None:
    """GET from the OKX v5 public API. Returns the `data` list or None."""
    global _OKX_UNAVAILABLE
    if _OKX_UNAVAILABLE:
        return None

    for base in OKX_HOSTS:
        _rate_limit()
        try:
            resp = requests.get(
                f"{base}{path}", params=params, timeout=REQUEST_TIMEOUT
            )
        except Exception as e:  # noqa: BLE001 - try the next mirror
            logger.warning("OKX API error %s: %s", path, e)
            continue
        if resp.status_code in (401, 403, 451):
            _OKX_UNAVAILABLE = True
            logger.warning(
                "OKX blocked (HTTP %s) on %s - not retrying this run",
                resp.status_code, path,
            )
            return None
        try:
            payload = resp.json()
        except Exception:  # noqa: BLE001
            continue
        if not isinstance(payload, dict) or str(payload.get("code")) != "0":
            return None
        data = payload.get("data")
        return data if isinstance(data, list) else None
    return None


def _okx_open_interest(symbol: str) -> dict | None:
    """Current OI in USD plus a ~24h change from OKX."""
    inst = _okx_inst_id(symbol)
    if not inst:
        return None
    rows = _okx_get(
        "/api/v5/public/open-interest", {"instType": "SWAP", "instId": inst}
    )
    if not rows:
        return None
    try:
        oi = float(rows[0].get("oi") or 0)
        oi_usd = float(rows[0].get("oiUsd") or 0)
    except (TypeError, ValueError, IndexError):
        return None
    if oi <= 0:
        return None

    change = 0.0
    # open-interest-volume is [ts, oi, volume] points, newest first. The change
    # is measured between the newest point and the closest one >= 24h older.
    hist = _okx_get(
        "/api/v5/rubik/stat/contracts/open-interest-volume",
        {"ccy": symbol.upper()[:-4], "period": "1H"},
    )
    if isinstance(hist, list) and len(hist) >= 2:
        try:
            pts = sorted((int(r[0]), float(r[1])) for r in hist if len(r) >= 2)
            if len(pts) >= 2:
                newest_ts, newest_oi = pts[-1]
                cutoff = newest_ts - 24 * 3600 * 1000
                older = [v for ts, v in pts if ts <= cutoff]
                base = older[-1] if older else pts[0][1]
                if base > 0:
                    change = round((newest_oi - base) / base * 100, 2)
        except (TypeError, ValueError, IndexError):
            pass

    return {"oi": oi, "oi_usd": oi_usd, "oi_change_24h": change}


def _okx_funding_rate(symbol: str) -> dict | None:
    """Most recent funding rate from OKX."""
    inst = _okx_inst_id(symbol)
    if not inst:
        return None
    rows = _okx_get("/api/v5/public/funding-rate", {"instId": inst})
    if not rows:
        return None
    try:
        return {
            "funding_rate": float(rows[0].get("fundingRate") or 0),
            "funding_time": int(rows[0].get("fundingTime") or 0),
        }
    except (TypeError, ValueError, IndexError):
        return None


def _okx_long_short_ratio(symbol: str) -> dict | None:
    """Long/short account ratio from OKX (already expressed as a ratio)."""
    symbol = symbol.upper()
    if not symbol.endswith("USDT") or len(symbol) <= 4:
        return None
    rows = _okx_get(
        "/api/v5/rubik/stat/contracts/long-short-account-ratio",
        {"ccy": symbol[:-4], "period": "1H"},
    )
    if not rows:
        return None
    try:
        ratio = float(rows[0][1])  # rows are [ts, ratio], newest first
    except (TypeError, ValueError, IndexError):
        return None
    if ratio <= 0:
        return None
    long_share = ratio / (1.0 + ratio)
    return {
        "long_short_ratio": round(ratio, 4),
        "long_account": round(long_share, 4),
        "short_account": round(1.0 - long_share, 4),
    }


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def get_open_interest(symbol: str) -> dict:
    """
    Return current open interest and 24h change for a symbol.

    Returns:
        {
            "oi": float,          # current OI in contracts
            "oi_usd": float,      # approximate OI in USD (if available)
            "oi_change_24h": float,# percent change over ~24h
            "source": str,        # binance / bybit / okx / unavailable
        }

    `source` is "unavailable" when every source failed. Callers must treat that
    as missing data, not as a flat market: the numeric fields are placeholders.
    """
    symbol = symbol.upper()
    cache_key = f"oi:{symbol}"
    cached = _get_cached(cache_key)
    if cached is not None:
        return cached

    result = {"oi": 0.0, "oi_usd": 0.0, "oi_change_24h": 0.0, "source": "unavailable"}

    # Current OI
    data = _binance_get("/fapi/v1/openInterest", {"symbol": symbol})
    if data and "openInterest" in data:
        result["oi"] = float(data["openInterest"])
        result["source"] = "binance"

    # Historical OI for 24h change (1h candles, 25 periods ~ 25h)
    hist = _binance_get(
        "/futures/data/openInterestHist",
        {"symbol": symbol, "period": "1h", "limit": 25},
    )
    if hist and isinstance(hist, list) and len(hist) >= 2:
        try:
            current_oi_usd = float(hist[-1].get("sumOpenInterestValue", 0))
            old_oi_usd = float(hist[0].get("sumOpenInterestValue", 0))
            result["oi_usd"] = current_oi_usd
            if old_oi_usd > 0:
                result["oi_change_24h"] = round(
                    (current_oi_usd - old_oi_usd) / old_oi_usd * 100, 2
                )
        except (ValueError, TypeError):
            pass

    # Binance unavailable (typically HTTP 451 from CI runners) -> Bybit -> OKX.
    if result["oi"] == 0.0:
        for name, fetch in (("bybit", _bybit_open_interest), ("okx", _okx_open_interest)):
            fallback = fetch(symbol)
            if fallback and fallback.get("oi", 0.0) > 0:
                result.update(fallback)
                result["source"] = name
                break

    _set_cached(cache_key, result)
    return result


def get_funding_rate(symbol: str) -> dict:
    """
    Return the most recent funding rate.

    Returns:
        {
            "funding_rate": float,   # e.g. 0.0001 = 0.01%
            "funding_time": int,     # unix ms timestamp
            "source": str,           # binance / bybit / okx / unavailable
        }
    """
    symbol = symbol.upper()
    cache_key = f"fr:{symbol}"
    cached = _get_cached(cache_key)
    if cached is not None:
        return cached

    result = {"funding_rate": 0.0, "funding_time": 0, "source": "unavailable"}

    data = _binance_get("/fapi/v1/fundingRate", {"symbol": symbol, "limit": 1})
    if data and isinstance(data, list) and len(data) > 0:
        try:
            result["funding_rate"] = float(data[0].get("fundingRate", 0))
            result["funding_time"] = int(data[0].get("fundingTime", 0))
            result["source"] = "binance"
        except (ValueError, TypeError):
            pass

    # funding_time == 0 means no Binance row came back -> Bybit -> OKX
    if result["funding_time"] == 0:
        for name, fetch in (("bybit", _bybit_funding_rate), ("okx", _okx_funding_rate)):
            fallback = fetch(symbol)
            if fallback and fallback.get("funding_time"):
                result.update(fallback)
                result["source"] = name
                break

    _set_cached(cache_key, result)
    return result


def get_long_short_ratio(symbol: str) -> dict:
    """
    Return the global long/short account ratio.

    Returns:
        {
            "long_short_ratio": float,  # >1 means more long accounts
            "long_account": float,      # fraction (0-1)
            "short_account": float,     # fraction (0-1)
        }
    """
    symbol = symbol.upper()
    cache_key = f"lsr:{symbol}"
    cached = _get_cached(cache_key)
    if cached is not None:
        return cached

    result = {
        "long_short_ratio": 1.0,
        "long_account": 0.5,
        "short_account": 0.5,
        "source": "unavailable",
    }

    found = False
    data = _binance_get(
        "/futures/data/globalLongShortAccountRatio",
        {"symbol": symbol, "period": "1h", "limit": 1},
    )
    if data and isinstance(data, list) and len(data) > 0:
        try:
            result["long_short_ratio"] = float(data[0].get("longShortRatio", 1.0))
            result["long_account"] = float(data[0].get("longAccount", 0.5))
            result["short_account"] = float(data[0].get("shortAccount", 0.5))
            result["source"] = "binance"
            found = True
        except (ValueError, TypeError):
            pass

    # No Binance row -> Bybit account-ratio -> OKX long-short-account-ratio
    if not found:
        for name, fetch in (
            ("bybit", _bybit_long_short_ratio),
            ("okx", _okx_long_short_ratio),
        ):
            fallback = fetch(symbol)
            if fallback:
                result.update(fallback)
                result["source"] = name
                break

    _set_cached(cache_key, result)
    return result


def _interpret_signal(oi_change_24h: float, funding_rate: float, ls_ratio: float) -> str:
    """
    Simple heuristic to interpret derivatives data.

    BULLISH: rising OI + positive funding + more longs (momentum continuation)
    BEARISH: rising OI + negative funding + more shorts
    Nuance: extreme funding can signal contrarian reversal, but we keep it simple.
    """
    score = 0

    # OI change component
    if oi_change_24h > 5:
        score += 1  # strong inflow
    elif oi_change_24h < -5:
        score -= 1  # deleveraging

    # Funding rate component
    if funding_rate > 0.0005:
        score += 1  # heavily long
    elif funding_rate < -0.0005:
        score -= 1  # heavily short
    # Extreme funding is contrarian
    if funding_rate > 0.001:
        score -= 1  # overleveraged longs, risk of squeeze
    elif funding_rate < -0.001:
        score += 1  # overleveraged shorts, risk of squeeze

    # Long/short ratio component
    if ls_ratio > 1.5:
        score += 1
    elif ls_ratio < 0.67:
        score -= 1

    if score >= 2:
        return "BULLISH"
    elif score <= -2:
        return "BEARISH"
    return "NEUTRAL"


def get_derivatives_snapshot(symbol: str) -> dict:
    """
    Combined derivatives snapshot for a symbol.

    Returns:
        {
            "oi": float,              # current OI in USD
            "oi_change_24h": float,   # percent change
            "funding_rate": float,    # current funding rate
            "long_short_ratio": float,# >1 = more longs
            "signal": str,            # "BULLISH" / "BEARISH" / "NEUTRAL"
            "source": str,            # which source answered, comma-joined
            "available": bool,        # False = every field below is a placeholder
        }

    `available` is the field to gate on. When it is False the numbers are the
    documented neutral defaults (oi=0, funding=0, ratio=1.0) and reflect a data
    outage, not a flat market -- downstream consumers should skip the features
    rather than learn from them.
    """
    oi_data = get_open_interest(symbol)
    fr_data = get_funding_rate(symbol)
    ls_data = get_long_short_ratio(symbol)

    oi_usd = oi_data["oi_usd"] if oi_data["oi_usd"] > 0 else oi_data["oi"]
    funding = fr_data["funding_rate"]
    ls_ratio = ls_data["long_short_ratio"]
    oi_change = oi_data["oi_change_24h"]

    live = [s.get("source") for s in (oi_data, fr_data, ls_data)]
    live = [s for s in live if s and s != "unavailable"]

    return {
        "oi": oi_usd,
        "oi_change_24h": oi_change,
        "funding_rate": funding,
        "long_short_ratio": ls_ratio,
        "signal": _interpret_signal(oi_change, funding, ls_ratio),
        "source": ",".join(dict.fromkeys(live)) or "unavailable",
        "available": bool(live),
    }


def get_derivatives_batch(symbols: list[str]) -> dict[str, dict]:
    """
    Batch derivatives snapshot for multiple symbols.

    Returns dict mapping symbol -> snapshot.
    """
    results = {}
    for sym in symbols:
        try:
            results[sym.upper()] = get_derivatives_snapshot(sym)
        except Exception as e:
            logger.warning("Failed to get derivatives for %s: %s", sym, e)
            results[sym.upper()] = {
                "oi": 0.0,
                "oi_change_24h": 0.0,
                "funding_rate": 0.0,
                "long_short_ratio": 1.0,
                "signal": "NEUTRAL",
                "source": "unavailable",
                "available": False,
            }
    return results


# ---------------------------------------------------------------------------
# Coinalyze Aggregated API (cross-exchange: Binance+OKX+Bybit+dYdX)
# Requires COINALYZE_API_KEY environment variable
# ---------------------------------------------------------------------------
COINALYZE_BASE = "https://api.coinalyze.net/v1"

def _get_coinalyze_key():
    """Get Coinalyze API key from environment."""
    import os
    return os.environ.get("COINALYZE_API_KEY", "")


def _coinalyze_get(path: str, params: dict | None = None) -> dict | list | None:
    """GET from Coinalyze API with rate limiting."""
    api_key = _get_coinalyze_key()
    if not api_key:
        return None
    _rate_limit()
    url = f"{COINALYZE_BASE}{path}"
    if params is None:
        params = {}
    params["api_key"] = api_key
    try:
        resp = requests.get(url, params=params, timeout=REQUEST_TIMEOUT)
        resp.raise_for_status()
        return resp.json()
    except Exception as e:
        logger.warning("Coinalyze API error %s: %s", path, e)
        return None


# Coinalyze symbol mapping (their format uses _PERP.A for aggregated)
_COINALYZE_SYMBOLS = {
    "BTCUSDT": "BTCUSD_PERP.A",
    "ETHUSDT": "ETHUSD_PERP.A",
    "SOLUSDT": "SOLUSD_PERP.A",
    "XRPUSDT": "XRPUSD_PERP.A",
    "DOTUSDT": "DOTUSD_PERP.A",
    "LINKUSDT": "LINKUSD_PERP.A",
    "ADAUSDT": "ADAUSD_PERP.A",
    "NEARUSDT": "NEARUSD_PERP.A",
    "TRXUSDT": "TRXUSD_PERP.A",
    "INJUSDT": "INJUSD_PERP.A",
    "AVAXUSDT": "AVAXUSD_PERP.A",
    "DOGEUSDT": "DOGEUSD_PERP.A",
}


def get_aggregated_oi(symbol: str) -> dict:
    """Get AGGREGATED open interest across all exchanges for a symbol.

    This is strictly better than single-exchange (Binance) data because
    it includes OKX, Bybit, dYdX, and others in one number.
    """
    cache_key = f"cz_oi:{symbol}"
    cached = _get_cached(cache_key)
    if cached is not None:
        return cached

    cz_sym = _COINALYZE_SYMBOLS.get(symbol.upper())
    if not cz_sym:
        return {"aggregated_oi": 0.0, "source": "coinalyze", "available": False}

    data = _coinalyze_get("/open-interest", {"symbols": cz_sym})
    result = {"aggregated_oi": 0.0, "source": "coinalyze", "available": False}

    if data and isinstance(data, list) and len(data) > 0:
        try:
            result["aggregated_oi"] = float(data[0].get("value", 0))
            result["available"] = True
        except (ValueError, TypeError):
            pass

    _set_cached(cache_key, result)
    return result


def get_aggregated_funding(symbol: str) -> dict:
    """Get aggregated predicted funding rate across exchanges."""
    cache_key = f"cz_fr:{symbol}"
    cached = _get_cached(cache_key)
    if cached is not None:
        return cached

    cz_sym = _COINALYZE_SYMBOLS.get(symbol.upper())
    if not cz_sym:
        return {"predicted_funding": 0.0, "source": "coinalyze", "available": False}

    data = _coinalyze_get("/predicted-funding-rate", {"symbols": cz_sym})
    result = {"predicted_funding": 0.0, "source": "coinalyze", "available": False}

    if data and isinstance(data, list) and len(data) > 0:
        try:
            result["predicted_funding"] = float(data[0].get("value", 0))
            result["available"] = True
        except (ValueError, TypeError):
            pass

    _set_cached(cache_key, result)
    return result


def get_aggregated_liquidations(symbol: str) -> dict:
    """Get recent aggregated liquidation data."""
    cache_key = f"cz_liq:{symbol}"
    cached = _get_cached(cache_key)
    if cached is not None:
        return cached

    cz_sym = _COINALYZE_SYMBOLS.get(symbol.upper())
    if not cz_sym:
        return {"long_liquidations": 0.0, "short_liquidations": 0.0, "source": "coinalyze", "available": False}

    data = _coinalyze_get("/liquidation-history", {"symbols": cz_sym, "interval": "1hour", "limit": 1})
    result = {"long_liquidations": 0.0, "short_liquidations": 0.0, "source": "coinalyze", "available": False}

    if data and isinstance(data, list) and len(data) > 0:
        try:
            entry = data[0].get("history", [{}])
            if entry and isinstance(entry, list) and len(entry) > 0:
                result["long_liquidations"] = float(entry[-1].get("l", 0))
                result["short_liquidations"] = float(entry[-1].get("s", 0))
                result["available"] = True
        except (ValueError, TypeError, IndexError):
            pass

    _set_cached(cache_key, result)
    return result


def get_aggregated_snapshot(symbol: str) -> dict:
    """Combined Coinalyze aggregated snapshot -- OI + funding + liquidations.

    Falls back to Binance-only data if Coinalyze key is not available.
    """
    agg_oi = get_aggregated_oi(symbol)
    agg_fr = get_aggregated_funding(symbol)
    agg_liq = get_aggregated_liquidations(symbol)

    if not agg_oi.get("available"):
        # Fallback to Binance-only
        return get_derivatives_snapshot(symbol)

    # Merge with Binance data for long/short ratio (Coinalyze may not have it free)
    ls_data = get_long_short_ratio(symbol)
    oi_data = get_open_interest(symbol)

    return {
        "oi": agg_oi.get("aggregated_oi", 0.0),
        "oi_change_24h": oi_data.get("oi_change_24h", 0.0),
        "funding_rate": agg_fr.get("predicted_funding", 0.0) if agg_fr.get("available") else get_funding_rate(symbol).get("funding_rate", 0.0),
        "long_short_ratio": ls_data.get("long_short_ratio", 1.0),
        "long_liquidations": agg_liq.get("long_liquidations", 0.0),
        "short_liquidations": agg_liq.get("short_liquidations", 0.0),
        "signal": _interpret_signal(oi_data.get("oi_change_24h", 0.0),
                                     agg_fr.get("predicted_funding", 0.0) if agg_fr.get("available") else get_funding_rate(symbol).get("funding_rate", 0.0),
                                     ls_data.get("long_short_ratio", 1.0)),
        "source": "coinalyze_aggregated",
    }


# ---------------------------------------------------------------------------
# CLI test
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")

    test_symbols = ["BTCUSDT", "ETHUSDT", "SOLUSDT"]

    print("=" * 60)
    print("Coinalyze / Binance Derivatives Client -- Test Run")
    print("=" * 60)

    for sym in test_symbols:
        print(f"\n--- {sym} ---")
        snap = get_derivatives_snapshot(sym)
        oi_display = snap["oi"]
        if oi_display > 1_000_000_000:
            oi_str = f"${oi_display / 1e9:.2f}B"
        elif oi_display > 1_000_000:
            oi_str = f"${oi_display / 1e6:.1f}M"
        else:
            oi_str = f"${oi_display:,.0f}"

        print(f"  Open Interest:    {oi_str}")
        print(f"  OI Change (24h):  {snap['oi_change_24h']:+.2f}%")
        print(f"  Funding Rate:     {snap['funding_rate']:.6f} ({snap['funding_rate']*100:.4f}%)")
        print(f"  L/S Ratio:        {snap['long_short_ratio']:.3f}")
        print(f"  Signal:           {snap['signal']}")

    # Test caching -- second call should be instant
    print("\n--- Cache test (BTCUSDT again, should be instant) ---")
    t0 = time.time()
    snap2 = get_derivatives_snapshot("BTCUSDT")
    elapsed = time.time() - t0
    print(f"  Cached call took {elapsed*1000:.1f}ms (expected <10ms)")

    print("\n--- Batch test ---")
    batch = get_derivatives_batch(["BTCUSDT", "ETHUSDT"])
    for sym, data in batch.items():
        print(f"  {sym}: OI={data['oi']:.0f}, signal={data['signal']}")

    print("\nDone.")
