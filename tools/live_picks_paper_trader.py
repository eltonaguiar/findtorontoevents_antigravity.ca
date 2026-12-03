#!/usr/bin/env python3
"""
tools/live_picks_paper_trader.py

Hourly paper trading tracker for existing picks.
Reads dashboard/live_picks.json, fetches live prices, tracks unrealized PnL
per pick and per asset class. Appends results to
reports/live_picks_paper_trading/YYYY-MM-DD.jsonl.

Designed for PAPER trading only — no real capital deployed.
All picks are existing alpha_engine strategies (regime_crash, regime_strong_bear,
regime_mild_bull, regime_mild_bear, regime_accumulation).

M-108 GATES: No directional strategy has passed. These picks are tracked
for observation only, not as recommendations.
"""

from __future__ import annotations

import json
import sys
import urllib.request
import urllib.error
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PICKS_FILE = ROOT / "dashboard" / "live_picks.json"
OUT_DIR = ROOT / "reports" / "live_picks_paper_trading"
OUT_DIR.mkdir(parents=True, exist_ok=True)

UA = {"User-Agent": "live-picks-paper-trader/1.0"}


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
    binance_symbol = symbol.replace("/", "").upper()
    url = f"https://api.binance.com/api/v3/ticker/price?symbol={binance_symbol}"
    data = fetch_json(url)
    if "error" in data:
        url = f"https://api1.binance.com/api/v3/ticker/price?symbol={binance_symbol}"
        data = fetch_json(url)
    if "error" in data or "price" not in data:
        return None
    try:
        return float(data["price"])
    except (ValueError, TypeError):
        return None


def fetch_yahoo_price(symbol: str) -> float | None:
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
    if asset_class == "CRYPTO":
        return fetch_binance_price(symbol)
    else:
        return fetch_yahoo_price(symbol)


def analyze_pick(pick: dict) -> dict:
    symbol = pick["symbol"]
    side = pick["side"]
    entry = pick["entry_price"]
    asset_class = pick.get("metadata", {}).get("asset_class", "UNKNOWN")
    strategy = pick.get("strategy", "unknown")
    system = pick.get("system", "unknown")
    confidence = pick.get("metadata", {}).get("confidence", 0.0)

    current = get_price(symbol, asset_class)
    if current is None:
        return {
            "timestamp": now(),
            "symbol": symbol,
            "asset_class": asset_class,
            "side": side,
            "strategy": strategy,
            "system": system,
            "confidence": confidence,
            "entry_price": entry,
            "current_price": None,
            "unrealized_pnl_pct": None,
            "status": "PRICE_FETCH_FAILED",
        }

    if side == "LONG":
        pnl_pct = (current - entry) / entry * 100
    else:
        pnl_pct = (entry - current) / entry * 100

    tp = pick.get("take_profit")
    sl = pick.get("stop_loss")
    status = "OPEN"
    if side == "LONG":
        if tp and current >= tp:
            status = "TP_HIT"
        elif sl and current <= sl:
            status = "SL_HIT"
    else:
        if tp and current <= tp:
            status = "TP_HIT"
        elif sl and current >= sl:
            status = "SL_HIT"

    return {
        "timestamp": now(),
        "symbol": symbol,
        "asset_class": asset_class,
        "side": side,
        "strategy": strategy,
        "system": system,
        "confidence": confidence,
        "entry_price": entry,
        "current_price": current,
        "unrealized_pnl_pct": round(pnl_pct, 4),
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
    total_unrealized = 0.0
    n_with_price = 0

    for pick in picks:
        result = analyze_pick(pick)
        results.append(result)
        if result["current_price"] is not None:
            total_unrealized += result["unrealized_pnl_pct"]
            n_with_price += 1

    avg_pnl = total_unrealized / n_with_price if n_with_price > 0 else 0.0

    report = {
        "timestamp": now(),
        "n_active_picks": len(results),
        "n_with_price": n_with_price,
        "avg_unrealized_pnl_pct": round(avg_pnl, 4),
        "total_unrealized_pnl_pct": round(total_unrealized, 4),
        "picks": results,
    }

    date_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    out_file = OUT_DIR / f"{date_str}.jsonl"
    with open(out_file, "a") as f:
        f.write(json.dumps(report) + "\n")

    print(f"=== Live Picks Paper Trading — {now()} ===")
    print(f"Active picks: {len(results)}, with live price: {n_with_price}")
    print(f"Avg unrealized PnL: {avg_pnl:+.2f}%")
    print(f"Total unrealized PnL: {total_unrealized:+.2f}%")
    print()
    for r in results:
        if r["current_price"] is not None:
            print(
                f"  {r['symbol']} {r['side']:>5} {r['strategy']:<25} "
                f"entry={r['entry_price']:.2f} current={r['current_price']:.2f} "
                f"pnl={r['unrealized_pnl_pct']:+.2f}% status={r['status']}"
            )
        else:
            print(f"  {r['symbol']} {r['side']:>5} {r['strategy']:<25} PRICE_FETCH_FAILED")
    print(f"\nReport written to {out_file}")


if __name__ == "__main__":
    main()
