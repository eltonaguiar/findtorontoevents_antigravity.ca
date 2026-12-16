#!/usr/bin/env python3
"""Fetch daily klines for the crypto research lanes (spot + USD-M perp).

Why a cache instead of a live call
  Every carry number in this repo has to be reproducible offline: the funding
  archive ends at a fixed date, so the price legs must be pinned to the same
  window or the basis mark silently mixes vintages.

Outputs (JSONL, one bar per line, t = open time ms):
  ${PANEL_DIR:-/tmp/opencode/panel}/<SYMBOL>.jsonl    Binance spot 1d
  ${PERP_DIR:-/tmp/opencode/perp}/<SYMBOL>.jsonl      Binance USD-M perp 1d

Consumers:
  tools/carry_basis_pnl.py      (both legs, 5 majors)
  tools/carry_walkforward.py    (coin selection, both legs)
  cross-sectional research      (spot panel, 30 symbols)

Usage:
  python3 tools/fetch_klines_daily.py                 # 5 majors, spot + perp
  python3 tools/fetch_klines_daily.py --wide          # 30 symbols, spot only
  python3 tools/fetch_klines_daily.py --start 2021-01-01
"""
from __future__ import annotations

import argparse
import calendar
import json
import os
import time
import urllib.request

MAJORS = ["BTCUSDT", "ETHUSDT", "BNBUSDT", "SOLUSDT", "XRPUSDT"]
WIDE = MAJORS + ["ADAUSDT", "DOGEUSDT", "AVAXUSDT", "DOTUSDT", "LINKUSDT",
                 "LTCUSDT", "TRXUSDT", "ATOMUSDT", "ETCUSDT", "XLMUSDT",
                 "BCHUSDT", "FILUSDT", "EOSUSDT", "ALGOUSDT", "ZECUSDT",
                 "DASHUSDT", "COMPUSDT", "CRVUSDT", "SUSHIUSDT", "YFIUSDT",
                 "SNXUSDT", "UNIUSDT", "AAVEUSDT", "RUNEUSDT", "NEARUSDT"]
DAY_MS = 86_400_000


def _start_ms(date_str: str) -> int:
    return calendar.timegm(time.strptime(date_str, "%Y-%m-%d")) * 1000


def _get(url: str, tries: int = 4):
    for i in range(tries):
        try:
            with urllib.request.urlopen(url, timeout=30) as r:
                return json.loads(r.read())
        except Exception:
            time.sleep(2 * (i + 1))
    raise RuntimeError(f"failed {url}")


def fetch(base: str, symbol: str, start_ms: int) -> list[dict]:
    rows, cur = [], start_ms
    while True:
        url = (f"{base}?symbol={symbol}&interval=1d&startTime={cur}&limit=1000")
        batch = _get(url)
        if not batch:
            break
        rows += [{"t": k[0], "o": float(k[1]), "h": float(k[2]),
                  "l": float(k[3]), "c": float(k[4]), "v": float(k[5])} for k in batch]
        if len(batch) < 1000:
            break
        cur = batch[-1][0] + DAY_MS
        time.sleep(0.15)
    return rows


def write(path: str, rows: list[dict]) -> None:
    with open(path, "w") as f:
        for r in rows:
            f.write(json.dumps(r) + "\n")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", default="2021-01-01")
    ap.add_argument("--wide", action="store_true", help="30 symbols, spot only")
    ap.add_argument("--force", action="store_true", help="refetch existing files")
    args = ap.parse_args()

    start_ms = _start_ms(args.start)
    spot_dir = os.environ.get("PANEL_DIR", "/tmp/opencode/panel")
    perp_dir = os.environ.get("PERP_DIR", "/tmp/opencode/perp")
    os.makedirs(spot_dir, exist_ok=True)
    os.makedirs(perp_dir, exist_ok=True)

    symbols = WIDE if args.wide else MAJORS
    bases = [("spot", "https://api.binance.com/api/v3/klines", spot_dir)]
    if not args.wide:
        bases.append(("perp", "https://fapi.binance.com/fapi/v1/klines", perp_dir))

    for sym in symbols:
        for label, base, outdir in bases:
            path = os.path.join(outdir, sym + ".jsonl")
            if os.path.exists(path) and os.path.getsize(path) > 1000 and not args.force:
                continue
            try:
                rows = fetch(base, sym, start_ms)
            except Exception as e:
                print(f"FAIL {label} {sym}: {e}")
                continue
            write(path, rows)
            if rows:
                d0 = time.strftime("%Y-%m-%d", time.gmtime(rows[0]["t"] / 1000))
                d1 = time.strftime("%Y-%m-%d", time.gmtime(rows[-1]["t"] / 1000))
                print(f"{label} {sym}: {len(rows)} bars {d0} -> {d1}")
            else:
                print(f"{label} {sym}: EMPTY")


if __name__ == "__main__":
    main()
