#!/usr/bin/env python3
"""Fetch mark price at each funding interval from Binance USD-M.

Enriches data/funding_rate_archive/{symbol}.jsonl with the mark price at the
funding timestamp, producing data/funding_rate_archive_markprice/{symbol}.jsonl
with rows {symbol, funding_time_ms, funding_rate, mark_price, source}.

Mark-price MTM at the funding timestamp is the data blocker missing from the
funding-rate archive (the collector records funding_rate only). Binance's
/fapi/v1/markPriceKlines returns 1-minute mark-price OHLCV and needs no key,
no login, works at delisted-stock-grade granularity.

Sources (all free, no key):
  funding rate -> data/funding_rate_archive/{symbol}.jsonl
  mark price    -> https://fapi.binance.com/fapi/v1/markPriceKlines
                  interval=1m, startTime=<funding ts>, limit=1

Usage:
  python tools/fetch_markprice_history.py            # all archived symbols
  python tools/fetch_markprice_history.py --symbol BTCUSDT
  python tools/fetch_markprice_history.py --symbol BTCUSDT --since 2026-01-01
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC_DIR = ROOT / "data" / "funding_rate_archive"
OUT_DIR = ROOT / "data" / "funding_rate_archive_markprice"

UA = {"User-Agent": "markprice-history/1.0 (research sidecar)"}
BASE = "https://fapi.binance.com/fapi/v1/markPriceKlines"

if sys.platform == "win32":
    for _s in (sys.stdout, sys.stderr):
        if hasattr(_s, "reconfigure"):
            try:
                _s.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


def ms_of(iso: str) -> int:
    return int(datetime.fromisoformat(iso).replace(tzinfo=timezone.utc).timestamp() * 1000)


def fetch_mark(symbol: str, ts_ms: int, timeout: int = 30):
    """Fetch the 1m mark-price kline at ts_ms. Returns float close price or None."""
    import urllib.request, urllib.error
    url = f"{BASE}?symbol={symbol}&interval=1m&startTime={ts_ms}&limit=1"
    try:
        req = urllib.request.Request(url, headers=UA)
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8", "replace"))
        if isinstance(data, list) and data:
            row = data[0]
            return float(row[4])  # close = mark price at the interval open
    except (urllib.error.URLError, urllib.error.HTTPError,
            ValueError, TimeoutError, OSError):
        return None
    return None


def load_funding(symbol: str) -> list[dict]:
    path = SRC_DIR / f"{symbol}.jsonl"
    if not path.exists():
        return []
    out = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except ValueError:
            continue
        if isinstance(obj, dict) and obj.get("funding_time_ms") is not None:
            out.append(obj)
    return out


def load_existing(symbol: str) -> set[int]:
    path = OUT_DIR / f"{symbol}.jsonl"
    if not path.exists():
        return set()
    s = set()
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except ValueError:
            continue
        if isinstance(obj, dict) and obj.get("funding_time_ms") is not None:
            s.add(int(obj["funding_time_ms"]))
    return s


def write_rows(symbol: str, rows: list[dict]) -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    path = OUT_DIR / f"{symbol}.jsonl"
    tmp = path.with_suffix(path.suffix + ".tmp")
    by_ts: dict[int, dict] = {}
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines() if path.exists() else []:
        try:
            o = json.loads(line)
        except ValueError:
            continue
        if isinstance(o, dict) and o.get("funding_time_ms") is not None:
            by_ts[int(o["funding_time_ms"])] = o
    for r in rows:
        by_ts[int(r["funding_time_ms"])] = r
    merged = [by_ts[k] for k in sorted(by_ts)]
    body = "\n".join(json.dumps(r, separators=(",", ":")) for r in merged)
    tmp.write_text(body + ("\n" if body else ""), encoding="utf-8")
    import os
    os.replace(tmp, path)


def enrich(symbol: str, since_ms: int | None) -> int:
    funding = load_funding(symbol)
    if not funding:
        print(f"  {symbol}: no funding archive rows; skipping")
        return 0
    already = load_existing(symbol)
    new_rows: list[dict] = []
    fetched = 0
    for r in funding:
        ts = int(r["funding_time_ms"])
        if since_ms is not None and ts < since_ms:
            continue
        if ts in already:
            continue
        price = fetch_mark(symbol, ts)
        if price is None:
            print(f"  {symbol} {ts}: mark price fetch failed; skipping row")
            continue
        new_rows.append({
            "symbol": symbol,
            "funding_time_ms": ts,
            "funding_rate": r.get("funding_rate"),
            "mark_price": price,
            "source": r.get("source", "okx"),
        })
        fetched += 1
        if fetched % 50 == 0:
            time.sleep(0.2)
    if new_rows:
        write_rows(symbol, new_rows)
    print(f"  {symbol}: {len(funding)} funding rows, {already.__len__()} already archived, {fetched} mark prices fetched, {len(new_rows)} new rows")
    return len(new_rows)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--symbol", default=None, help="single symbol to enrich")
    ap.add_argument("--since", default=None, help="ISO date; only fetch rows at/after this")
    args = ap.parse_args()

    since_ms = ms_of(args.since) if args.since else None

    if args.symbol:
        enrich(args.symbol.upper(), since_ms)
    else:
        total = 0
        for path in sorted(SRC_DIR.glob("*.jsonl")):
            sym = path.stem.upper()
            try:
                total += enrich(sym, since_ms)
            except Exception as exc:  # noqa: BLE001  — never kill the whole batch
                print(f"  {sym}: ERROR {exc}")
        print(f"total new mark-price rows: {total}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
