#!/usr/bin/env python3
"""Fetch daily klines for symbols the price caches never covered.

The paper book trades small alts (KAVAUSDT, ORCAUSDT, …) that the research caches
never downloaded, so `paper_trading.vol_sizing` sizes them at a neutral 1.0x and the
overlay silently covers only 62 % of the book. This fills that gap from the public
Binance REST API (spot first, USD-M futures as fallback for perp-only listings) and
writes `data/cache/binance_1d/{SYMBOL}_1d.csv` in the same
`Date,Open,High,Low,Close,Volume` shape as the other daily caches.

    python3 tools/research/fetch_binance_daily.py KAVAUSDT ORCAUSDT ...
    python3 tools/research/fetch_binance_daily.py --from-paper-book
"""
from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
OUT = REPO / "data" / "cache" / "binance_1d"
PAPER_BOOK = REPO / "paper_trading" / "data" / "closed_picks.json"

SPOT = "https://data-api.binance.vision/api/v3/klines"
FUT = "https://fapi.binance.com/fapi/v1/klines"
LIMIT = 1000


def _get(url: str) -> list | None:
    try:
        with urllib.request.urlopen(url, timeout=25) as r:
            return json.loads(r.read().decode())
    except (urllib.error.HTTPError, urllib.error.URLError, ValueError, TimeoutError):
        return None


def fetch(symbol: str) -> dict:
    for venue, base in (("spot", SPOT), ("futures", FUT)):
        rows = _get(f"{base}?symbol={symbol}&interval=1d&limit={LIMIT}")
        if rows:
            OUT.mkdir(parents=True, exist_ok=True)
            path = OUT / f"{symbol}_1d.csv"
            lines = ["Date,Open,High,Low,Close,Volume"]
            for k in rows:
                ts = time.strftime("%Y-%m-%d", time.gmtime(int(k[0]) / 1000))
                lines.append(f"{ts},{k[1]},{k[2]},{k[3]},{k[4]},{k[7]}")
            path.write_text("\n".join(lines) + "\n")
            return {"symbol": symbol, "venue": venue, "bars": len(rows),
                    "first": lines[1].split(",")[0], "last": lines[-1].split(",")[0]}
    return {"symbol": symbol, "venue": None, "bars": 0, "error": "not listed on spot or futures"}


def paper_symbols() -> list[str]:
    return sorted({p["symbol"] for p in json.loads(PAPER_BOOK.read_text())})


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("symbols", nargs="*")
    ap.add_argument("--from-paper-book", action="store_true")
    args = ap.parse_args()
    syms = args.symbols or (paper_symbols() if args.from_paper_book else [])
    if not syms:
        ap.error("give symbols or --from-paper-book")
    results = [fetch(s) for s in syms]
    for r in results:
        if r["bars"]:
            print(f"{r['symbol']:12s} {r['venue']:8s} {r['bars']:4d} bars {r['first']}..{r['last']}")
        else:
            print(f"{r['symbol']:12s} MISSING  {r['error']}")
    ok = sum(1 for r in results if r["bars"])
    print(f"\n{ok}/{len(results)} symbols cached -> {OUT.relative_to(REPO)}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
