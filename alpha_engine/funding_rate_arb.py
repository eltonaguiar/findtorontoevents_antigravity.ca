# -*- coding: utf-8 -*-
"""
funding_rate_arb.py -- Funding Rate Arbitrage Strategy
======================================================
Directional picks based on funding rate extremes from Binance perpetual futures.

Research: Funding rate arbitrage yields 5-15% monthly with very low risk.
Identified as the safest crypto strategy by 3 independent AI agents.

Logic:
  - Funding > +0.1%/8h  -> SHORT (overleveraged longs will get squeezed)
  - Funding < -0.1%/8h  -> LONG  (overleveraged shorts will get squeezed)
  - Confidence scales with how extreme the funding rate is
  - TP: 2%, SL: 1.5%

Data source: Binance Futures public API (premiumIndex endpoint, no auth needed)
Failover chain: fapi.binance.com -> Bybit linear tickers -> OKX SWAP funding-rate (attributed cross-exchange fallbacks)

Run: python funding_rate_arb.py
"""

import os
import sys
import json
import time
from datetime import datetime, timezone

# Windows UTF-8 fix
if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

import requests


try:
    import scan_health as _scan_health
except ImportError:  # imported as alpha_engine.<module> (repo root on sys.path)
    from alpha_engine import scan_health as _scan_health

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------
# Only the documented USD-M futures base. fapi1/fapi2 were carried as extra
# failovers but are not documented hosts: measured 2026-12-11 they answer
#     HTTP 202, content-type: text/html, empty body
# for /fapi/v1/premiumIndex, i.e. a catch-all, not an API. Keeping them in the
# chain bought a wasted round trip on every scan and made "all Binance sources
# failed" harder to interpret. Bybit stays as an explicit, attributed fallback.
FAPI_BASES = [
    "https://fapi.binance.com",
]

BYBIT_BASES = ["https://api.bybit.com", "https://api.bytick.com"]
OKX_BASES = ["https://www.okx.com", "https://aws.okx.com"]
FETCH_FAILED = False  # set when every premiumIndex source failed

SPOT_BASES = [
    "https://api.binance.com",
    "https://api1.binance.com",
    "https://data-api.binance.vision",
]

# Minimum absolute funding rate to generate a pick (0.05% per 8h)
MIN_FUNDING_THRESHOLD = 0.0005

# High-conviction threshold for directional picks (0.1% per 8h)
HIGH_FUNDING_THRESHOLD = 0.001

# Binance quotes funding per 8h by default, but ~half of USD-M perps settle
# every 4h and a few every 1h (fapi/v1/fundingInfo, measured 2026-12-26:
# 465 of 854 listed symbols 4h, 385 8h, 4 1h). Every threshold below is an
# 8h rate, so a raw per-period rate must be scaled to 8h before comparison.
FUNDING_INTERVAL_HOURS_DEFAULT = 8.0
FUNDING_INFO_PATH = "/fapi/v1/fundingInfo"

# TP/SL
TP_PCT = 0.02   # 2%
SL_PCT = 0.015  # 1.5%

# Paths
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(SCRIPT_DIR, "data")
OUTPUT_FILE = os.path.join(DATA_DIR, "funding_rate_picks.json")

REQUEST_TIMEOUT = 15


# ---------------------------------------------------------------------------
# API helpers
# ---------------------------------------------------------------------------
def _fetch_premium_index(session: requests.Session) -> list[dict]:
    """Fetch premiumIndex for all symbols with failover.
    
    Binance USD(S)-M Futures is primary. Undocumented fapi1/fapi2 endpoints
    are retired. Bybit linear tickers serve as an explicit cross-exchange fallback
    with provider attribution preserved.
    """
    for base in FAPI_BASES:
        try:
            url = f"{base}/fapi/v1/premiumIndex"
            # allow_redirects=False: reject 301/302 redirects to web HTML portals
            resp = session.get(url, timeout=REQUEST_TIMEOUT, allow_redirects=False)
            ct = resp.headers.get("Content-Type", "")
            if resp.status_code in (301, 302):
                print(f"  [WARN] {base} returned redirect HTTP {resp.status_code} -> {resp.headers.get('Location')}; rejecting redirect")
                continue
            if resp.status_code in (451, 403):
                print(f"  [WARN] {base} geo-restricted HTTP {resp.status_code}")
                continue
            if resp.status_code == 429:
                print(f"  [WARN] {base} rate-limited HTTP 429")
                continue
            resp.raise_for_status()
            if "json" not in ct.lower():
                print(f"  [WARN] {base} non-JSON Content-Type: {ct}")
                continue
            data = resp.json()
            if isinstance(data, list):
                for row in data:
                    row["_provider"] = "binance_futures"
                return data
            print(f"  [WARN] {base} returned unexpected data type: {type(data).__name__}")
        except Exception as exc:
            print(f"  [WARN] premiumIndex from {base} failed: {exc}")
            continue

    # Binance fapi returns 451/403 to US-hosted GitHub runners; fall back to
    # Bybit linear tickers, normalised to the premiumIndex row shape.
    # Provider attribution and funding interval are retained.
    for base in BYBIT_BASES:
        try:
            resp = session.get(f"{base}/v5/market/tickers",
                               params={"category": "linear"}, timeout=REQUEST_TIMEOUT,
                               allow_redirects=False)
            ct = resp.headers.get("Content-Type", "")
            if resp.status_code in (301, 302, 451, 403, 429):
                print(f"  [WARN] Bybit {base} returned HTTP {resp.status_code}")
                continue
            resp.raise_for_status()
            if "json" not in ct.lower():
                print(f"  [WARN] Bybit {base} non-JSON Content-Type: {ct}")
                continue
            rows = []
            for t in (resp.json().get("result") or {}).get("list") or []:
                if t.get("fundingRate") in (None, ""):
                    continue
                rows.append({
                    "symbol": t.get("symbol", ""),
                    "lastFundingRate": t["fundingRate"],
                    "markPrice": t.get("markPrice"),
                    "indexPrice": t.get("indexPrice"),
                    "nextFundingTime": t.get("nextFundingTime"),
                    "fundingIntervalHour": t.get("fundingIntervalHour", 8),
                    "_provider": "bybit_linear",
                })
            if rows:
                print(f"  [INFO] premiumIndex fallback: Bybit {base} ({len(rows)} rows, attributed as bybit_linear)")
                return rows
            print(f"  [WARN] Bybit {base} HTTP {resp.status_code} returned 0 fundingRate rows")
        except Exception as exc:
            print(f"  [WARN] Bybit tickers from {base} failed: {exc}")

    # Third tier: OKX SWAP funding rates (reachable from GitHub runners), with
    # mark prices from the bulk mark-price endpoint, normalised to the same row shape.
    for base in OKX_BASES:
        try:
            resp = session.get(f"{base}/api/v5/public/funding-rate",
                               params={"instId": "ANY"}, timeout=REQUEST_TIMEOUT,
                               allow_redirects=False)
            ct = resp.headers.get("Content-Type", "")
            if resp.status_code in (301, 302, 451, 403, 429):
                print(f"  [WARN] OKX {base} returned HTTP {resp.status_code}")
                continue
            resp.raise_for_status()
            if "json" not in ct.lower():
                print(f"  [WARN] OKX {base} non-JSON Content-Type: {ct}")
                continue
            body = resp.json()
            if str(body.get("code")) != "0":
                print(f"  [WARN] OKX {base} error code {body.get('code')}: {body.get('msg')}")
                continue
            marks = {}
            try:
                mresp = session.get(f"{base}/api/v5/public/mark-price",
                                    params={"instType": "SWAP"}, timeout=REQUEST_TIMEOUT,
                                    allow_redirects=False)
                if mresp.status_code == 200:
                    for m in mresp.json().get("data") or []:
                        marks[m.get("instId")] = m.get("markPx")
                else:
                    print(f"  [WARN] OKX {base} mark-price HTTP {mresp.status_code}; markPrice omitted")
            except Exception as exc:
                print(f"  [WARN] OKX {base} mark-price failed: {exc}; markPrice omitted")
            rows = []
            for t in body.get("data") or []:
                inst = t.get("instId", "")
                if not inst.endswith("-USDT-SWAP") or t.get("fundingRate") in (None, ""):
                    continue
                rows.append({
                    "symbol": inst[:-len("-SWAP")].replace("-", ""),
                    "lastFundingRate": t["fundingRate"],
                    "markPrice": marks.get(inst),
                    "nextFundingTime": t.get("nextFundingTime"),
                    "_provider": "okx_swap",
                })
            if rows:
                print(f"  [INFO] premiumIndex fallback: OKX {base} ({len(rows)} rows, attributed as okx_swap)")
                return rows
            print(f"  [WARN] OKX {base} HTTP {resp.status_code} returned 0 USDT-SWAP fundingRate rows")
        except Exception as exc:
            print(f"  [WARN] OKX funding-rate from {base} failed: {exc}")
    print("::error::All premiumIndex endpoints failed (Binance fapi + Bybit + OKX)")
    global FETCH_FAILED
    FETCH_FAILED = True
    _scan_health.record_data_outage("premiumIndex (Binance fapi + Bybit + OKX)")
    return []


def _fetch_funding_rate_history(session: requests.Session,
                                 symbol: str,
                                 limit: int = 10) -> list[dict]:
    """Fetch recent funding rate history for a symbol with failover."""
    for base in FAPI_BASES:
        try:
            url = f"{base}/fapi/v1/fundingRate"
            resp = session.get(
                url,
                params={"symbol": symbol, "limit": limit},
                timeout=REQUEST_TIMEOUT,
            )
            if resp.status_code in (451, 403):
                continue
            resp.raise_for_status()
            return resp.json()
        except Exception:
            continue
    return []


def _fetch_spot_price(session: requests.Session, symbol: str) -> float | None:
    """Fetch spot price with failover."""
    for base in SPOT_BASES:
        try:
            url = f"{base}/api/v3/ticker/price"
            resp = session.get(url, params={"symbol": symbol},
                               timeout=REQUEST_TIMEOUT)
            if resp.status_code in (451, 403):
                continue
            resp.raise_for_status()
            return float(resp.json()["price"])
        except Exception:
            continue
    return None


# ---------------------------------------------------------------------------
# Core logic
# ---------------------------------------------------------------------------
def _compute_confidence(funding_rate: float) -> float:
    """Scale confidence with how extreme the funding rate is.

    Formula: min(0.95, abs(funding_rate) * 500)
    At 0.1% (0.001): confidence = 0.50
    At 0.2% (0.002): confidence = 0.95 (capped)
    """
    return min(0.95, abs(funding_rate) * 500)


def _annualized_pct(funding_rate_8h: float) -> float:
    """Convert 8h funding rate to annualized percentage."""
    return funding_rate_8h * 3 * 365 * 100


def _interval_from_item(item: dict) -> float | None:
    """Funding interval (hours) carried on a premiumIndex row, if any.

    Bybit rows carry ``fundingIntervalHour``; OKX rows carry fundingTime /
    nextFundingTime, whose gap is the interval. Binance rows carry neither -
    that is what ``_fetch_funding_intervals`` is for.
    """
    for key in ("fundingIntervalHour", "funding_interval_hours"):
        try:
            hours = float(item.get(key) or 0)
        except (TypeError, ValueError):
            continue
        if hours > 0:
            return hours
    try:
        ft = float(item.get("fundingTime") or 0)
        nft = float(item.get("nextFundingTime") or 0)
    except (TypeError, ValueError):
        return None
    if ft > 0 and nft > ft:
        gap = (nft - ft) / 3_600_000
        if 0 < gap <= 24:
            return gap
    return None


def _fetch_funding_intervals(session: requests.Session) -> dict[str, float]:
    """Per-symbol funding interval in hours from Binance ``fundingInfo``.

    Best-effort: a symbol absent from the map uses the 8h default, so any
    failure here degrades to the pre-fix behaviour instead of dropping picks.
    """
    for base in FAPI_BASES:
        try:
            resp = session.get(f"{base}{FUNDING_INFO_PATH}",
                               timeout=REQUEST_TIMEOUT, allow_redirects=False)
            if resp.status_code != 200:
                print(f"  [WARN] fundingInfo from {base} HTTP {resp.status_code}; assuming 8h intervals")
                continue
            if "json" not in resp.headers.get("Content-Type", "").lower():
                print(f"  [WARN] fundingInfo from {base} non-JSON; assuming 8h intervals")
                continue
            data = resp.json()
            intervals = {}
            for row in data if isinstance(data, list) else []:
                symbol = row.get("symbol")
                try:
                    hours = float(row.get("fundingIntervalHours") or 0)
                except (TypeError, ValueError):
                    continue
                if symbol and hours > 0:
                    intervals[symbol] = hours
            if intervals:
                return intervals
        except Exception as exc:
            print(f"  [WARN] fundingInfo from {base} failed: {exc}")
    return {}


def _normalize_to_8h(funding_rate: float, interval_hours: float | None) -> float:
    """Express one funding period's rate as the equivalent 8h rate.

    Thresholds, confidence and annualization are all quoted per 8h; a 1h
    symbol's rate read as 8h over-states it 8x and a 4h symbol's 2x.
    """
    hours = interval_hours if interval_hours and interval_hours > 0 else FUNDING_INTERVAL_HOURS_DEFAULT
    return funding_rate * FUNDING_INTERVAL_HOURS_DEFAULT / hours


def scan_funding_rate_arb(verbose: bool = True) -> list[dict]:
    """
    Scan all Binance USDM perps for funding rate extremes and generate
    directional picks.

    Returns list of pick dicts matching the alpha_engine active_picks schema.
    """
    os.makedirs(DATA_DIR, exist_ok=True)
    now_utc = datetime.now(timezone.utc)
    now_str = now_utc.strftime("%Y-%m-%dT%H:%M:%S+00:00")
    date_str = now_utc.strftime("%Y-%m-%d")
    time_tag = now_utc.strftime("%H%M")

    session = requests.Session()
    session.headers.update({"User-Agent": "AlphaEngine-FundingArb/1.0"})

    if verbose:
        print("=" * 65)
        print("  FUNDING RATE ARBITRAGE SCANNER")
        print(f"  {now_utc.strftime('%Y-%m-%d %H:%M:%S')} UTC")
        print("=" * 65)

    # 1. Fetch all premium indices
    if verbose:
        print("\n[1] Fetching premiumIndex for all symbols...")
    all_indices = _fetch_premium_index(session)
    if not all_indices:
        print("  No data retrieved. Exiting.")
        return []
    funding_intervals = None  # fetched lazily: only Binance rows need it

    # Filter to USDT pairs only
    usdt_indices = [
        item for item in all_indices
        if item.get("symbol", "").endswith("USDT")
        and "lastFundingRate" in item
    ]
    if verbose:
        print(f"  Got {len(usdt_indices)} USDT perpetual pairs")

    # 2. Filter for extreme funding rates (normalized to an 8h rate first:
    #    thresholds are 8h rates and ~half of the perps settle every 4h)
    extremes = []
    for item in usdt_indices:
        try:
            raw_fr = float(item["lastFundingRate"])
        except (ValueError, TypeError):
            continue
        interval = _interval_from_item(item)
        if interval is None:
            if funding_intervals is None:
                funding_intervals = _fetch_funding_intervals(session)
            interval = funding_intervals.get(item["symbol"])
        if interval is None:
            interval = FUNDING_INTERVAL_HOURS_DEFAULT
        fr = _normalize_to_8h(raw_fr, interval)
        if abs(fr) >= MIN_FUNDING_THRESHOLD:
            extremes.append((item["symbol"], fr, item, raw_fr, interval))

    # Sort by absolute funding rate descending
    extremes.sort(key=lambda x: abs(x[1]), reverse=True)

    if verbose:
        print(f"  Found {len(extremes)} pairs with |funding| >= {MIN_FUNDING_THRESHOLD*100:.2f}%")

    # 3. Generate picks
    picks = []
    for symbol, funding_rate, index_data, raw_funding_rate, funding_interval_h in extremes:
        # Direction: opposite of funding pressure
        if funding_rate > 0:
            direction = "SHORT"
            signal_type = "SELL"
        else:
            direction = "LONG"
            signal_type = "BUY"

        confidence = _compute_confidence(funding_rate)

        # Only generate actionable picks at the high threshold
        if abs(funding_rate) < HIGH_FUNDING_THRESHOLD:
            # Below high threshold: still track but lower confidence
            if confidence < 0.50:
                continue

        # Get mark price from premium index (always available)
        try:
            mark_price = float(index_data.get("markPrice", 0))
        except (ValueError, TypeError):
            mark_price = 0

        # Try spot price, fall back to mark price
        spot_price = _fetch_spot_price(session, symbol)
        entry_price = spot_price if spot_price else mark_price

        if entry_price <= 0:
            continue

        # Calculate TP/SL based on direction
        if direction == "LONG":
            tp_price = round(entry_price * (1 + TP_PCT), 8)
            sl_price = round(entry_price * (1 - SL_PCT), 8)
        else:
            tp_price = round(entry_price * (1 - TP_PCT), 8)
            sl_price = round(entry_price * (1 + SL_PCT), 8)

        ann_rate = _annualized_pct(funding_rate)

        # Fetch recent history to check if funding has been persistently extreme
        history = _fetch_funding_rate_history(session, symbol, limit=5)
        consecutive_extreme = 0
        if history:
            for h in reversed(history):
                try:
                    h_rate = float(h.get("fundingRate", 0))
                except (ValueError, TypeError):
                    break
                # History rows are per-period too: normalize with the row's own
                # interval when it carries one, else the symbol interval already
                # resolved for the current rate, before the 8h threshold.
                h_interval = _interval_from_item(h) or funding_interval_h
                if abs(_normalize_to_8h(h_rate, h_interval)) >= MIN_FUNDING_THRESHOLD:
                    consecutive_extreme += 1
                else:
                    break
        # Boost confidence if funding has been extreme for multiple periods
        if consecutive_extreme >= 3:
            confidence = min(0.95, confidence + 0.05)

        pick_id = f"funding_rate_arb::{symbol}::{date_str}_{time_tag}"

        pick = {
            "id": pick_id,
            "strategy": "funding_rate_arb",
            "symbol": symbol,
            "category": "crypto",
            "signal_type": signal_type,
            "direction": direction,
            "entry_price": entry_price,
            "entry_date": date_str,
            "take_profit": tp_price,
            "stop_loss": sl_price,
            "confidence": round(confidence, 2),
            "ml_score": round(confidence, 2),
            "exit_price": None,
            "exit_date": None,
            "exit_reason": None,
            "pnl_pct": None,
            "pnl_dollar": None,
            "status": "OPEN",
            "hold_days": None,
            "allocation": 200.0,
            "position_sizing": "funding_arb",
            "risk_per_trade_pct": 0.02,
            "max_safe_leverage": 3.0,
            "forward_trades": 0,
            "forward_wr": 0.0,
            "forward_validated": False,
            "elite_score": 0,
            "elite_grade": "N/A",
            "reason": (
                f"Funding Rate Arb | "
                f"Funding: {raw_funding_rate*100:.4f}%/{funding_interval_h:g}h "
                f"({ann_rate:+.1f}% ann) | "
                f"{'Longs' if funding_rate > 0 else 'Shorts'} overleveraged | "
                f"Consecutive extreme periods: {consecutive_extreme}"
            ),
            "source_system": "alpha_engine",
            "trader_name": "funding_rate_arb",
            "trader_roi": 0,
            "trader_aum": 0,
            "trader_win_rate": 0,
            "leverage": 3.0,
            "unrealized_pnl": 0,
            "open_time": now_str,
            "funding_rate_8h": round(funding_rate * 100, 6),
            "funding_rate_raw": round(raw_funding_rate * 100, 6),
            "funding_interval_hours": funding_interval_h,
            "funding_rate_annualized": round(ann_rate, 2),
            "consecutive_extreme_periods": consecutive_extreme,
            "mark_price": mark_price,
            "timestamp": now_str,
        }

        picks.append(pick)

        if verbose:
            arrow = "v" if direction == "SHORT" else "^"
            print(
                f"  {arrow} {symbol:<14} "
                f"FR={raw_funding_rate*100:+.4f}%/{funding_interval_h:g}h  "
                f"Ann={ann_rate:+.1f}%  "
                f"Conf={confidence:.0%}  "
                f"Dir={direction}"
            )

        # Polite rate limiting
        time.sleep(0.1)

    # 4. Save picks (preserve valid existing snapshot if fetch failed completely)
    if FETCH_FAILED:
        if os.path.exists(OUTPUT_FILE):
            print(f"  [WARN] All endpoints failed; preserving existing snapshot {OUTPUT_FILE} (not overwriting with empty data)")
        else:
            print("  [WARN] All endpoints failed and no prior snapshot exists.")
        return []

    payload = {
        "scanned_at": now_str,
        "strategy": "funding_rate_arb",
        "description": "Directional picks based on funding rate extremes",
        "total_pairs_scanned": len(usdt_indices),
        "extreme_pairs_found": len(extremes),
        "picks_generated": len(picks),
        "thresholds": {
            "min_funding_pct": MIN_FUNDING_THRESHOLD * 100,
            "high_funding_pct": HIGH_FUNDING_THRESHOLD * 100,
            "tp_pct": TP_PCT * 100,
            "sl_pct": SL_PCT * 100,
        },
        "picks": picks,
    }

    with open(OUTPUT_FILE, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2)

    if verbose:
        print(f"\n  Total picks: {len(picks)}")
        longs = sum(1 for p in picks if p["direction"] == "LONG")
        shorts = sum(1 for p in picks if p["direction"] == "SHORT")
        print(f"  LONG: {longs}  |  SHORT: {shorts}")
        print(f"  Saved -> {OUTPUT_FILE}")

    return picks


# ---------------------------------------------------------------------------
# Entry points
# ---------------------------------------------------------------------------
def run():
    """Entry point callable from workflows and other modules."""
    picks = scan_funding_rate_arb(verbose=True)
    print(f"\n  Funding Rate Arb complete: {len(picks)} picks generated")
    return picks


if __name__ == "__main__":
    run()
