#!/usr/bin/env python3
"""Reverse-engineer top daily/hourly gainers across free markets → pattern candidates.

PAPER / exploratory. Emits feature co-occurrence stats — NOT proven edge.
Does not write hypothesis_registry (M-107) — candidates land in theory_lab/gainers/.
"""
from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import yfinance as yf

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "theory_lab" / "gainers"

# Liquid free-data universes (extend over time; no placeholders presented as fills)
UNIVERSES = {
    "EQUITY": [
        "AAPL", "MSFT", "NVDA", "GOOGL", "AMZN", "META", "TSLA", "AVGO", "JPM", "XOM",
        "UNH", "JNJ", "WMT", "PG", "HD", "COST", "NFLX", "AMD", "ORCL", "BAC",
        "KO", "PEP", "MRK", "ABBV", "LIN", "ADBE", "CRM", "CSCO", "DIS", "INTC",
    ],
    "ETF": ["SPY", "QQQ", "IWM", "DIA", "XLF", "XLE", "XLV", "XLK", "XLP", "XLU", "GLD", "SLV", "TLT", "HYG", "EEM"],
    "CRYPTO": ["BTC-USD", "ETH-USD", "SOL-USD", "XRP-USD", "DOGE-USD", "ADA-USD", "AVAX-USD", "LINK-USD", "DOT-USD", "LTC-USD"],
    "FOREX": ["EURUSD=X", "GBPUSD=X", "USDJPY=X", "AUDUSD=X", "USDCAD=X", "USDCHF=X", "NZDUSD=X", "EURJPY=X", "GBPJPY=X", "EURGBP=X"],
    "BOND": ["TLT", "IEF", "SHY", "BND", "TIP", "LQD", "HYG", "AGG", "SGOV", "BIL"],
    "COMMODITY": ["GLD", "SLV", "USO", "UNG", "DBA", "CPER", "PDBC"],
}


def _rsi(close: pd.Series, n: int = 14) -> float:
    d = close.diff()
    up = d.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    rs = float(up.iloc[-1] / dn.iloc[-1]) if float(dn.iloc[-1]) > 0 else 999.0
    return 100 - (100 / (1 + rs))


def features_for(symbol: str, period: str, interval: str) -> dict | None:
    try:
        h = yf.Ticker(symbol).history(period=period, interval=interval, auto_adjust=True)
    except Exception as exc:
        return {"symbol": symbol, "error": f"{type(exc).__name__}: {exc}"}
    if h is None or len(h) < 30:
        return {"symbol": symbol, "error": "insufficient_bars"}
    c = h.Close
    last = float(c.iloc[-1])
    ret_1 = float(c.iloc[-1] / c.iloc[-2] - 1) if len(c) > 1 else 0.0
    look = min(len(c) - 1, 12 if interval.endswith("h") or interval.endswith("m") else 5)
    ret_horizon = float(c.iloc[-1] / c.iloc[-1 - look] - 1)
    sma20 = float(c.tail(20).mean())
    sma50 = float(c.tail(50).mean()) if len(c) >= 50 else sma20
    vol = h["Volume"] if "Volume" in h.columns else None
    vol_z = None
    if vol is not None and float(vol.tail(20).std() or 0) > 0:
        vol_z = float((vol.iloc[-1] - vol.tail(20).mean()) / vol.tail(20).std())
    # candle shape last bar
    o, hi, lo, cl = map(float, (h.Open.iloc[-1], h.High.iloc[-1], h.Low.iloc[-1], h.Close.iloc[-1]))
    rng = max(hi - lo, 1e-12)
    body = abs(cl - o)
    return {
        "symbol": symbol,
        "last": last,
        "ret_1": ret_1,
        "ret_horizon": ret_horizon,
        "rsi14": _rsi(c),
        "above_sma20": last > sma20,
        "above_sma50": last > sma50,
        "sma20_slope_up": sma20 > float(c.tail(25).head(5).mean()) if len(c) >= 25 else None,
        "vol_z20": vol_z,
        "bullish_bar": cl > o,
        "body_frac": body / rng,
        "close_loc": (cl - lo) / rng,
    }


def pattern_votes(rows: list[dict], top_frac: float = 0.2) -> dict:
    ok = [r for r in rows if "error" not in r]
    if len(ok) < 5:
        return {"n": len(ok), "note": "too_few", "patterns": []}
    ok = sorted(ok, key=lambda r: r["ret_horizon"], reverse=True)
    k = max(1, int(len(ok) * top_frac))
    top = ok[:k]
    bottom = ok[-k:]

    def rate(group, pred):
        return sum(1 for r in group if pred(r)) / len(group)

    candidates = []
    checks = [
        ("rsi_lt_30", lambda r: r["rsi14"] < 30),
        ("rsi_gt_70", lambda r: r["rsi14"] > 70),
        ("above_sma20", lambda r: r["above_sma20"]),
        ("above_sma50", lambda r: r["above_sma50"]),
        ("vol_z_gt_1", lambda r: (r.get("vol_z20") or 0) > 1),
        ("bullish_bar", lambda r: r["bullish_bar"]),
        ("close_near_high", lambda r: r["close_loc"] > 0.8),
    ]
    for name, pred in checks:
        rt = rate(top, pred)
        rb = rate(bottom, pred)
        candidates.append({
            "feature": name,
            "top_rate": round(rt, 3),
            "bottom_rate": round(rb, 3),
            "lift_top_vs_bottom": round(rt - rb, 3),
            "proven": False,
            "note": "descriptive co-occurrence only — needs paper + paired-excess",
        })
    candidates.sort(key=lambda x: -abs(x["lift_top_vs_bottom"]))
    return {
        "n": len(ok),
        "top_k": k,
        "top_symbols": [r["symbol"] for r in top],
        "bottom_symbols": [r["symbol"] for r in bottom],
        "patterns": candidates,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--interval", default="1d", help="1d or 1h")
    ap.add_argument("--period", default="3mo")
    ap.add_argument("--classes", nargs="*", default=list(UNIVERSES.keys()))
    args = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    summary = {"generated_at": datetime.now(timezone.utc).isoformat(), "interval": args.interval, "period": args.period, "by_class": {}}

    for klass in args.classes:
        syms = UNIVERSES.get(klass) or []
        rows = [features_for(s, args.period, args.interval) for s in syms]
        vote = pattern_votes(rows)
        payload = {"asset_class": klass, "rows": rows, "reverse_engineer": vote, "money": "PAPER_ONLY"}
        path = OUT / f"{klass}_{args.interval}_{stamp}.json"
        path.write_text(json.dumps(payload, indent=2) + "\n")
        summary["by_class"][klass] = {
            "file": str(path.relative_to(ROOT)),
            "top": vote.get("top_symbols"),
            "top_patterns": (vote.get("patterns") or [])[:5],
        }
        print(klass, "top", vote.get("top_symbols"), "best_lift", (vote.get("patterns") or [{}])[0])

    (OUT / "latest_summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print("wrote", OUT / "latest_summary.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
