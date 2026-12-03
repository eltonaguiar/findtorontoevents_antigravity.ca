#!/usr/bin/env python3
"""
tools/live_picks_asset_class_scan.py

Recurring analysis: scan live picks against live markets per asset class.
Runs on a cron schedule, fetches live prices from Binance (crypto) and
Yahoo Finance (stocks/forex/ETF), compares against entry prices in
dashboard/live_picks.json, and writes a per-asset-class report.

Output: reports/live_picks_asset_class/<date>.jsonl — one JSON line per run.
Each line contains per-asset-class breakdown:
  - n_picks, avg_unrealized_pnl_pct, cost_adjusted_net_pct, total_unrealized_pnl_pct
  - picks_underwater (pnl < -cost), picks_approaching_sl, picks_approaching_tp
  - per_asset_class: {symbol, side, entry, current, pnl_pct, cost_bps, cost_adjusted_pnl, status}
"""

from __future__ import annotations

import json
import os
import sys
import urllib.request
import urllib.error
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PICKS_FILE = ROOT / "dashboard" / "live_picks.json"
OUT_DIR = ROOT / "reports" / "live_picks_asset_class"
OUT_DIR.mkdir(parents=True, exist_ok=True)

# Round-trip cost per asset class (bps)
COST_BPS = {
    "STOCKS": 10.0,   # 5-12bp per side, use midpoint
    "CRYPTO": 6.0,    # 4-8bp per side, use midpoint
    "FOREX": 4.0,     # 2bp per side, use midpoint
    "ETF": 10.0,      # same as stocks
    "FUTURES": 8.0,
    "BOND": 8.0,
    "COMMODITY": 8.0,
    "UNKNOWN": 10.0,
}

UA = {"User-Agent": "live-picks-asset-class-scan/1.0"}


def now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def fetch_json(url: str, timeout: int = 10):
    try:
        req = urllib.request.Request(url, headers=UA)
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode())
    except Exception as e:
        return {"error": str(e)}


def fetch_binance_price(symbol: str) -> float | None:
    """Fetch live price from Binance for crypto symbols."""
    # Convert symbol format: BTCUSDT -> BTCUSDT (Binance format)
    binance_symbol = symbol.replace("/", "").upper()
    url = f"https://api.binance.com/api/v3/ticker/price?symbol={binance_symbol}"
    data = fetch_json(url)
    if "error" in data:
        # Try api1.binance.com
        url = f"https://api1.binance.com/api/v3/ticker/price?symbol={binance_symbol}"
        data = fetch_json(url)
    if "error" in data or "price" not in data:
        return None
    try:
        return float(data["price"])
    except (ValueError, TypeError):
        return None


def fetch_yahoo_price(symbol: str) -> float | None:
    """Fetch live price from Yahoo Finance for stocks/forex/ETF."""
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}?range=1d&interval=1d"
    data = fetch_json(url)
    if "error" in data or "chart" not in data:
        return None
    try:
        result = data["chart"]["result"][0]
        meta = result["meta"]
        return float(meta["regularMarketPrice"])
    except (ValueError, TypeError, KeyError, IndexError):
        return None


def get_price(symbol: str, asset_class: str) -> float | None:
    """Get live price based on asset class."""
    if asset_class == "CRYPTO":
        return fetch_binance_price(symbol)
    else:
        return fetch_yahoo_price(symbol)


def analyze_pick(pick: dict) -> dict:
    """Analyze a single pick with live price."""
    symbol = pick["symbol"]
    side = pick["side"]
    entry = pick["entry_price"]
    asset_class = pick.get("metadata", {}).get("asset_class", "UNKNOWN")
    cost_bps = COST_BPS.get(asset_class, 10.0)

    current = get_price(symbol, asset_class)
    if current is None:
        return {
            "symbol": symbol,
            "asset_class": asset_class,
            "side": side,
            "entry_price": entry,
            "current_price": None,
            "status": "PRICE_FETCH_FAILED",
        }

    # Calculate unrealized PnL %
    if side == "LONG":
        pnl_pct = (current - entry) / entry * 100
    else:
        pnl_pct = (entry - current) / entry * 100

    # Cost-adjusted PnL (subtract round-trip cost in bps)
    cost_pct = cost_bps / 10000 * 100  # convert bps to %
    cost_adjusted_pnl = pnl_pct - cost_pct

    # Determine status
    tp = pick.get("take_profit")
    sl = pick.get("stop_loss")
    status = "OPEN"

    if side == "LONG":
        if tp and current >= tp:
            status = "TP_HIT"
        elif sl and current <= sl:
            status = "SL_HIT"
        elif cost_adjusted_pnl < 0:
            status = "UNDERWATER_AFTER_COST"
    else:  # SHORT
        if tp and current <= tp:
            status = "TP_HIT"
        elif sl and current >= sl:
            status = "SL_HIT"
        elif cost_adjusted_pnl < 0:
            status = "UNDERWATER_AFTER_COST"

    return {
        "symbol": symbol,
        "asset_class": asset_class,
        "side": side,
        "entry_price": entry,
        "current_price": current,
        "pnl_pct": round(pnl_pct, 4),
        "cost_bps": cost_bps,
        "cost_adjusted_pnl_pct": round(cost_adjusted_pnl, 4),
        "status": status,
        "take_profit": tp,
        "stop_loss": sl,
    }


def main():
    if not PICKS_FILE.exists():
        print(f"ERROR: {PICKS_FILE} not found", file=sys.stderr)
        sys.exit(1)

    with open(PICKS_FILE) as f:
        data = json.load(f)

    picks = data.get("active_picks", [])
    if not picks:
        print("No active picks found", file=sys.stderr)
        sys.exit(0)

    results = []
    per_asset = {}

    for pick in picks:
        result = analyze_pick(pick)
        results.append(result)

        ac = result["asset_class"]
        if ac not in per_asset:
            per_asset[ac] = {
                "n_picks": 0,
                "total_pnl_pct": 0.0,
                "total_cost_adjusted_pnl_pct": 0.0,
                "underwater_after_cost": 0,
                "tp_hit": 0,
                "sl_hit": 0,
                "price_fetch_failed": 0,
                "symbols": [],
            }

        pa = per_asset[ac]
        pa["n_picks"] += 1
        if result["current_price"] is not None:
            pa["total_pnl_pct"] += result["pnl_pct"]
            pa["total_cost_adjusted_pnl_pct"] += result["cost_adjusted_pnl_pct"]
        if result["status"] == "UNDERWATER_AFTER_COST":
            pa["underwater_after_cost"] += 1
        if result["status"] == "TP_HIT":
            pa["tp_hit"] += 1
        if result["status"] == "SL_HIT":
            pa["sl_hit"] += 1
        if result["status"] == "PRICE_FETCH_FAILED":
            pa["price_fetch_failed"] += 1
        pa["symbols"].append(result["symbol"])

    # Compute averages
    for ac, pa in per_asset.items():
        if pa["n_picks"] > 0:
            pa["avg_pnl_pct"] = round(pa["total_pnl_pct"] / pa["n_picks"], 4)
            pa["avg_cost_adjusted_pnl_pct"] = round(
                pa["total_cost_adjusted_pnl_pct"] / pa["n_picks"], 4
            )

    report = {
        "timestamp": now(),
        "n_total_picks": len(results),
        "per_asset_class": per_asset,
        "picks": results,
    }

    # Write JSONL line
    date_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    out_file = OUT_DIR / f"{date_str}.jsonl"
    with open(out_file, "a") as f:
        f.write(json.dumps(report) + "\n")

    # Print summary
    print(f"=== Live Picks Asset Class Scan — {now()} ===")
    print(f"Total active picks: {len(results)}")
    for ac, pa in sorted(per_asset.items()):
        print(f"\n{ac}:")
        print(f"  Picks: {pa['n_picks']}")
        print(f"  Avg PnL: {pa.get('avg_pnl_pct', 0):+.2f}%")
        print(f"  Avg Cost-Adj PnL: {pa.get('avg_cost_adjusted_pnl_pct', 0):+.2f}%")
        print(f"  Underwater after cost: {pa['underwater_after_cost']}")
        print(f"  TP hit: {pa['tp_hit']}, SL hit: {pa['sl_hit']}")
        print(f"  Price fetch failed: {pa['price_fetch_failed']}")
        print(f"  Symbols: {', '.join(pa['symbols'])}")

    print(f"\nReport written to {out_file}")


if __name__ == "__main__":
    main()
