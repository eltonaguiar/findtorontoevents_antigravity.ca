#!/usr/bin/env python3
"""
market_snapshot.py - read-only market-conditions snapshot for a small liquid set.

For each symbol it fetches recent daily OHLCV (yfinance, ~6 months), then computes:
last close, 1d %, 1w %, 20d realized vol (annualised), RSI(14), SMA50, SMA200,
price-above-SMA50/200 flags, and a one-line regime label.

Read-only: it never places orders, never touches an exchange trading endpoint, and
never writes market data. If a symbol's data is unavailable it is reported as
UNMEASURED with the error - never guessed, never synthesised.

Usage
-----
    python3 trading_scan/market_snapshot.py                 # default liquid set
    python3 trading_scan/market_snapshot.py --symbols SPY GC=F
    python3 trading_scan/market_snapshot.py --json           # machine-readable

Requires yfinance + pandas to actually fetch; without them every symbol is
UNMEASURED (the module still runs, which keeps it usable in minimal environments).
Exit code 0 always unless arguments are bad - data gaps are not errors.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Dict, List, Optional, Sequence

# Default liquid set per asset class (task scope).
DEFAULT_SYMBOLS: List[str] = [
    "BTC-USD", "ETH-USD",       # crypto
    "SPY", "QQQ", "NVDA",       # equity
    "EURUSD=X", "USDJPY=X",     # forex
    "GC=F", "CL=F",            # commodity
    "TLT",                     # bond / rates ETF
]

PERIOD = "1y"  # 6mo (~126 bars) cannot measure SMA200; 1y gives ~252 bars
FETCH_TIMEOUT_S = 10


def rsi(closes: Sequence[float], period: int = 14) -> Optional[float]:
    """Wilder RSI. Returns None when there are not enough bars."""
    if len(closes) < period + 1:
        return None
    gains, losses = [], []
    for i in range(1, len(closes)):
        d = closes[i] - closes[i - 1]
        gains.append(max(d, 0.0))
        losses.append(max(-d, 0.0))
    avg_g = sum(gains[:period]) / period
    avg_l = sum(losses[:period]) / period
    for i in range(period, len(gains)):
        avg_g = (avg_g * (period - 1) + gains[i]) / period
        avg_l = (avg_l * (period - 1) + losses[i]) / period
    if avg_l == 0:
        return 100.0
    rs = avg_g / avg_l
    return 100.0 - (100.0 / (1.0 + rs))


def sma(closes: Sequence[float], n: int) -> Optional[float]:
    if len(closes) < n:
        return None
    return sum(closes[-n:]) / n


def realized_vol(closes: Sequence[float], n: int = 20) -> Optional[float]:
    """Annualised stdev of log returns over the last n returns."""
    if len(closes) < n + 1:
        return None
    rets = [math.log(closes[i] / closes[i - 1]) for i in range(len(closes) - n, len(closes))]
    mu = sum(rets) / len(rets)
    var = sum((r - mu) ** 2 for r in rets) / (len(rets) - 1)
    return math.sqrt(var) * math.sqrt(252) * 100.0


def regime_label(last: float, s50: Optional[float], s200: Optional[float],
                 vol_pct: Optional[float]) -> str:
    """One-line regime. HIGH_VOL wins over trend when vol is extreme.

    When SMA200 is unavailable the label uses SMA50 only (never claims a
    200d trend it did not measure).
    """
    if vol_pct is not None and vol_pct >= 60.0:
        return "HIGH_VOL"
    if s50 is None:
        return "RANGE"
    if s200 is None:
        if last > s50 * 1.02:
            return "TREND_UP"
        if last < s50 * 0.98:
            return "TREND_DOWN"
        return "RANGE"
    if last > s50 > s200:
        return "TREND_UP"
    if last < s50 < s200:
        return "TREND_DOWN"
    return "RANGE"


def snapshot_symbol(symbol: str) -> Dict:
    """Fetch + compute for one symbol. On any failure -> UNMEASURED with the error."""
    out: Dict = {"symbol": symbol, "status": "UNMEASURED", "error": None}
    try:
        import yfinance as yf  # local import: keeps the module importable without it
        df = yf.download(symbol, period=PERIOD, interval="1d", progress=False,
                         auto_adjust=False, timeout=FETCH_TIMEOUT_S)
        if df is None or len(df) < 30:
            out["error"] = "no/insufficient data returned"
            return out
        close_col = df["Close"]
        if hasattr(close_col, "squeeze"):  # yfinance may return a 1-col DataFrame
            close_col = close_col.squeeze()
        closes = [float(x) for x in close_col.dropna().tolist()]
        if len(closes) < 30:
            out["error"] = "fewer than 30 closes"
            return out
        last = closes[-1]
        d1 = (closes[-1] / closes[-2] - 1.0) * 100.0 if len(closes) >= 2 else None
        d5 = (closes[-1] / closes[-6] - 1.0) * 100.0 if len(closes) >= 6 else None
        vol = realized_vol(closes, 20)
        r14 = rsi(closes, 14)
        s50 = sma(closes, 50)
        s200 = sma(closes, 200)
        out.update({
            "status": "LIVE",
            "last_close": round(last, 6),
            "chg_1d_pct": None if d1 is None else round(d1, 3),
            "chg_1w_pct": None if d5 is None else round(d5, 3),
            "vol_20d_ann_pct": None if vol is None else round(vol, 2),
            "rsi14": None if r14 is None else round(r14, 2),
            "sma50": None if s50 is None else round(s50, 6),
            "sma200": None if s200 is None else round(s200, 6),
            "above_sma50": None if s50 is None else bool(last > s50),
            "above_sma200": None if s200 is None else bool(last > s200),
            "bars": len(closes),
            "last_bar": str(df.index[-1].date()) if hasattr(df.index[-1], "date") else str(df.index[-1]),
            "regime": regime_label(last, s50, s200, vol),
        })
        return out
    except Exception as e:  # network, parse, provider - all become UNMEASURED
        out["error"] = f"{type(e).__name__}: {str(e)[:160]}"
        return out


def snapshot(symbols: Sequence[str]) -> List[Dict]:
    return [snapshot_symbol(s) for s in symbols]


def main(argv: Optional[Sequence[str]] = None) -> int:
    p = argparse.ArgumentParser(description="Read-only daily market snapshot (OHLCV -> regime metrics).")
    p.add_argument("--symbols", nargs="*", default=None, help="symbols to snapshot (default: liquid set)")
    p.add_argument("--json", action="store_true", help="print JSON instead of a table")
    args = p.parse_args(argv)
    syms = args.symbols or DEFAULT_SYMBOLS
    rows = snapshot(syms)
    if args.json:
        print(json.dumps(rows, indent=2))
        return 0
    hdr = f"{'symbol':10} {'status':11} {'last':>12} {'1d%':>8} {'1w%':>8} {'vol20':>8} {'rsi14':>6} {'>50d':>5} {'>200d':>6} regime"
    print(hdr)
    print("-" * len(hdr))
    for r in rows:
        if r["status"] != "LIVE":
            print(f"{r['symbol']:10} {'UNMEASURED':11} {'-':>12} {'-':>8} {'-':>8} {'-':>8} {'-':>6} {'-':>5} {'-':>6} {r['error']}")
            continue
        def f(v, w, p=2):
            return f"{'-':>{w}}" if v is None else f"{v:>{w}.{p}f}"
        print(f"{r['symbol']:10} {'LIVE':11} {f(r['last_close'],12,4)} {f(r['chg_1d_pct'],8)} "
              f"{f(r['chg_1w_pct'],8)} {f(r['vol_20d_ann_pct'],8,1)} {f(r['rsi14'],6,1)} "
              f"{str(r['above_sma50']):>5} {str(r['above_sma200']):>6} {r['regime']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
