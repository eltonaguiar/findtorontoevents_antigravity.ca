"""
FRED Macro Liquidity Client
=============================
Uses the Federal Reserve Economic Data (FRED) API to compute
the Arthur Hayes Net Liquidity Index:

    Net Liquidity = Fed Balance Sheet (WALCL) - Reverse Repo (RRPONTSYD) - TGA (WTREGEN)

When net liquidity rises, BTC tends to follow with a 2-6 week lag.
Previously our hayes_liquidity_index strategy used hardcoded proxies --
this module gives it REAL data.

Also provides yield curve inversion signal (10Y-2Y spread) and M2
money supply trend -- both proven macro predictors.

<<<<<<< HEAD
Requires: FRED_API_KEY environment variable
=======
Requires: nothing. Uses FRED_API_KEY when set; otherwise the keyless public
mirrors in bond_data_fred (Fed H.4.1 for WALCL/WTREGEN, NY Fed for RRPONTSYD).
>>>>>>> origin/main
Free tier: 120 requests/minute, 840,000+ time series

Usage:
    from fred_liquidity import get_net_liquidity, get_macro_signal
"""

import os
import time
import json
import logging
<<<<<<< HEAD
import urllib.request
=======
>>>>>>> origin/main
from datetime import datetime, timedelta, timezone

logger = logging.getLogger(__name__)

<<<<<<< HEAD
FRED_BASE = "https://api.stlouisfed.org/fred"
CACHE_TTL = 3600  # 1 hour -- FRED data updates weekly/daily
_cache: dict = {}

=======
CACHE_TTL = 3600  # 1 hour -- FRED data updates weekly/daily
_cache: dict = {}

# Per-process (== per scan run) noise control: FRED being down is one fact, not
# four. One warning names the degraded outputs instead of one per series.
_RUN_STATE: dict = {"degraded_warned": False, "degraded_outputs": set(),
                    "available_logged": False}

# Human names for the outputs this module degrades.
_DEGRADED_LABELS = {
    "net_liquidity": "net liquidity (WALCL/RRPONTSYD/WTREGEN)",
    "yield_curve": "the 10Y-2Y yield-curve signal",
}


def reset_run_state() -> None:
    """Clear the per-run warning state (tests / long-lived processes)."""
    _RUN_STATE["degraded_warned"] = False
    _RUN_STATE["degraded_outputs"] = set()
    _RUN_STATE["available_logged"] = False


def _warn_degraded_once(output: str, detail: str) -> None:
    """Emit exactly one warning per run naming the outputs that degraded.

    ``output`` is "net_liquidity" or "yield_curve". The first degraded output
    of the run produces the single warning; later ones (including the same one
    for other series) are debug-only.
    """
    _RUN_STATE.setdefault("degraded_outputs", set()).add(output)
    if _RUN_STATE["degraded_warned"]:
        logger.debug("[fred_liquidity] degraded (already reported): %s", detail)
        return
    _RUN_STATE["degraded_warned"] = True
    names = " and ".join(
        label for key, label in _DEGRADED_LABELS.items()
        if key in _RUN_STATE["degraded_outputs"])
    logger.warning(
        "[fred_liquidity] FRED unavailable — %s degraded to neutral defaults "
        "(available=False) for this run, so hayes_liquidity_index trades on no "
        "macro input from it: %s", names, detail)


>>>>>>> origin/main

def _get_api_key():
    return os.environ.get("FRED_API_KEY", "").strip()


<<<<<<< HEAD
def _fred_get(series_id: str, limit: int = 10) -> list[dict]:
    """Fetch recent observations for a FRED series."""
=======
def _fred_recent(series_id: str, limit: int) -> list[dict]:
    """Fetch recent observations through the shared bond_data_fred chain.

    Imported lazily and by both names because the scanner runs with
    ``alpha_engine/`` on sys.path and imports this module top-level.
    """
    try:
        from alpha_engine.bond_data_fred import fetch_fred_recent
    except ImportError:  # pragma: no cover - top-level import layout
        from bond_data_fred import fetch_fred_recent
    return fetch_fred_recent(series_id, limit=limit)


def _fred_get(series_id: str, limit: int = 10) -> list[dict]:
    """Fetch recent observations for a FRED series (newest first).

    Delegates to ``bond_data_fred.fetch_fred_recent``: keyed JSON when a key is
    present, keyless fredgraph.csv otherwise, one 400/401/403 probe per run and
    a 10s per-request cap. Previously every series paid its own doomed keyed
    request and logged its own ``FRED API error`` line.
    """
>>>>>>> origin/main
    cache_key = f"fred:{series_id}:{limit}"
    if cache_key in _cache:
        ts, val = _cache[cache_key]
        if time.time() - ts < CACHE_TTL:
            return val

<<<<<<< HEAD
    key = _get_api_key()
    if not key:
        return []

    try:
        params = {
            "series_id": series_id,
            "api_key": key,
            "file_type": "json",
            "sort_order": "desc",
            "limit": str(limit),
        }
        query = "&".join(f"{k}={v}" for k, v in params.items())
        url = f"{FRED_BASE}/series/observations?{query}"

        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        resp = urllib.request.urlopen(req, timeout=10)
        data = json.loads(resp.read())

        observations = []
        for obs in data.get("observations", []):
            try:
                val = float(obs["value"])
                observations.append({
                    "date": obs["date"],
                    "value": val,
                })
            except (ValueError, KeyError):
                continue

        _cache[cache_key] = (time.time(), observations)
        return observations

    except Exception as e:
        logger.warning("FRED API error for %s: %s", series_id, e)
        return []

=======
    try:
        observations = _fred_recent(series_id, limit)
    except Exception as e:  # defensive: never let FRED break the scan
        logger.debug("[fred_liquidity] FRED fetch for %s failed: %s", series_id, e)
        return []

    if observations:
        _cache[cache_key] = (time.time(), observations)
    return observations

>>>>>>> origin/main

def get_net_liquidity() -> dict:
    """Compute Arthur Hayes Net Liquidity Index from real FRED data.

    Formula: Net Liquidity = WALCL - RRPONTSYD - WTREGEN

    Where:
    - WALCL = Fed total assets (balance sheet size) -- updated weekly Wed
    - RRPONTSYD = Reverse repo operations -- updated daily
    - WTREGEN = Treasury General Account -- updated weekly Wed

    Returns:
        {
            "net_liquidity_b": float -- net liquidity in billions USD
            "fed_bs_b": float -- Fed balance sheet in billions
            "rrp_b": float -- reverse repo in billions
            "tga_b": float -- Treasury General Account in billions
            "liquidity_trend": str -- "EXPANDING" / "CONTRACTING" / "FLAT"
            "change_pct": float -- week-over-week change %
            "signal": str -- "BULLISH_BTC" / "BEARISH_BTC" / "NEUTRAL"
        }
    """
    # Fetch the three components (in millions)
    walcl = _fred_get("WALCL", limit=4)    # Fed balance sheet (weekly, millions)
    rrp = _fred_get("RRPONTSYD", limit=10)  # Reverse repo (daily, billions)
    tga = _fred_get("WTREGEN", limit=4)     # TGA (weekly, millions)

    result = {
        "net_liquidity_b": 0.0,
        "fed_bs_b": 0.0,
        "rrp_b": 0.0,
        "tga_b": 0.0,
        "liquidity_trend": "UNKNOWN",
        "change_pct": 0.0,
        "signal": "NEUTRAL",
        "available": False,
    }

    if not walcl or not rrp or not tga:
<<<<<<< HEAD
=======
        missing = [sid for sid, rows in (("WALCL", walcl), ("RRPONTSYD", rrp),
                                        ("WTREGEN", tga)) if not rows]
        _warn_degraded_once("net_liquidity",
                            f"net liquidity inputs missing: {', '.join(missing)}")
>>>>>>> origin/main
        return result

    try:
        # WALCL is in millions, convert to billions
        fed_bs = walcl[0]["value"] / 1000.0
        # RRPONTSYD is already in billions
        rrp_val = rrp[0]["value"]
        # WTREGEN is in millions, convert to billions
        tga_val = tga[0]["value"] / 1000.0

        net_liq = fed_bs - rrp_val - tga_val

        result["fed_bs_b"] = round(fed_bs, 1)
        result["rrp_b"] = round(rrp_val, 1)
        result["tga_b"] = round(tga_val, 1)
        result["net_liquidity_b"] = round(net_liq, 1)
        result["available"] = True

        # Week-over-week change
        if len(walcl) >= 2 and len(tga) >= 2:
            prev_fed = walcl[1]["value"] / 1000.0
            prev_tga = tga[1]["value"] / 1000.0
            # Use latest RRP for prev too (daily vs weekly mismatch)
            prev_rrp = rrp[min(5, len(rrp) - 1)]["value"] if len(rrp) > 5 else rrp_val
            prev_net = prev_fed - prev_rrp - prev_tga

            if prev_net != 0:
                change = (net_liq - prev_net) / abs(prev_net) * 100
                result["change_pct"] = round(change, 2)

                if change > 0.5:
                    result["liquidity_trend"] = "EXPANDING"
                    result["signal"] = "BULLISH_BTC"
                elif change < -0.5:
                    result["liquidity_trend"] = "CONTRACTING"
                    result["signal"] = "BEARISH_BTC"
                else:
                    result["liquidity_trend"] = "FLAT"
                    result["signal"] = "NEUTRAL"

<<<<<<< HEAD
=======
        # One greppable line per run: this is the evidence that the macro
        # liquidity input is real (the degraded path logs available=False).
        if not _RUN_STATE.get("available_logged"):
            _RUN_STATE["available_logged"] = True
            logger.info(
                "[fred_liquidity] net liquidity available: Fed BS $%.1fB - "
                "RRP $%.1fB - TGA $%.1fB = $%.1fB (%s, %+.2f%% WoW, as of %s)",
                fed_bs, rrp_val, tga_val, net_liq, result["liquidity_trend"],
                result["change_pct"], walcl[0].get("date"))

>>>>>>> origin/main
    except Exception as e:
        logger.warning("Net liquidity calculation error: %s", e)

    return result


def get_yield_curve() -> dict:
    """Get 10Y-2Y Treasury yield spread (yield curve).

    When inverted (spread < 0): recession signal, risk-off, bearish crypto
    When steep (spread > 1.0): growth signal, risk-on, bullish crypto
    """
    t10y2y = _fred_get("T10Y2Y", limit=5)  # 10Y-2Y spread (daily, percentage)

    if not t10y2y:
<<<<<<< HEAD
=======
        _warn_degraded_once("yield_curve",
                            "yield-curve inputs missing: T10Y2Y")
>>>>>>> origin/main
        return {"spread": 0.0, "signal": "NEUTRAL", "available": False}

    spread = t10y2y[0]["value"]
    prev_spread = t10y2y[-1]["value"] if len(t10y2y) > 1 else spread

    signal = "NEUTRAL"
    if spread < 0:
        signal = "INVERTED_BEARISH"
    elif spread < 0.3:
        signal = "FLAT_CAUTIOUS"
    elif spread > 1.0:
        signal = "STEEP_BULLISH"

    return {
        "spread": round(spread, 3),
        "prev_spread": round(prev_spread, 3),
        "trend": "STEEPENING" if spread > prev_spread else "FLATTENING",
        "signal": signal,
        "available": True,
    }


def get_macro_signal() -> dict:
    """Combined macro signal from FRED data.

    Merges net liquidity + yield curve into a single macro outlook.
    """
    liq = get_net_liquidity()
    yc = get_yield_curve()

    score = 0
    factors = []

    if liq.get("available"):
        if liq["signal"] == "BULLISH_BTC":
            score += 2
            factors.append(f"Net liquidity EXPANDING ({liq['change_pct']:+.1f}% WoW)")
        elif liq["signal"] == "BEARISH_BTC":
            score -= 2
            factors.append(f"Net liquidity CONTRACTING ({liq['change_pct']:+.1f}% WoW)")

    if yc.get("available"):
        if yc["signal"] == "INVERTED_BEARISH":
            score -= 1
            factors.append(f"Yield curve INVERTED ({yc['spread']:.2f}%)")
        elif yc["signal"] == "STEEP_BULLISH":
            score += 1
            factors.append(f"Yield curve STEEP ({yc['spread']:.2f}%)")

    if score >= 2:
        macro_signal = "STRONG_BULLISH"
    elif score >= 1:
        macro_signal = "MILD_BULLISH"
    elif score <= -2:
        macro_signal = "STRONG_BEARISH"
    elif score <= -1:
        macro_signal = "MILD_BEARISH"
    else:
        macro_signal = "NEUTRAL"

    return {
        "macro_signal": macro_signal,
        "macro_score": score,
        "factors": factors,
        "net_liquidity": liq,
        "yield_curve": yc,
    }


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    print("=" * 60)
    print("FRED Macro Liquidity -- Test Run")
    print("=" * 60)

    liq = get_net_liquidity()
    print(f"\nFed Balance Sheet: ${liq['fed_bs_b']:.0f}B")
    print(f"Reverse Repo:      ${liq['rrp_b']:.0f}B")
    print(f"Treasury (TGA):    ${liq['tga_b']:.0f}B")
    print(f"Net Liquidity:     ${liq['net_liquidity_b']:.0f}B")
    print(f"Trend:             {liq['liquidity_trend']} ({liq['change_pct']:+.2f}% WoW)")
    print(f"BTC Signal:        {liq['signal']}")

    yc = get_yield_curve()
    print(f"\nYield Curve (10Y-2Y): {yc.get('spread', 'N/A')}%")
    print(f"Signal: {yc.get('signal', 'N/A')}")

    macro = get_macro_signal()
    print(f"\nOverall Macro: {macro['macro_signal']} (score: {macro['macro_score']})")
    for f in macro["factors"]:
        print(f"  - {f}")
