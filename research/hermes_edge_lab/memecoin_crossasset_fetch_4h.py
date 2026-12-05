#!/usr/bin/env python
"""Fetch Binance SPOT 4h klines for the MEMECOIN cross-asset regime filter.

Symbols: BTCUSDT, DOGEUSDT (CRYPTO cache), SHIBUSDT, PEPEUSDT (MEMECOIN universe).
Full history, paginated at 1000 bars/request. Writes CSVs to
data/cache/ooshunt/CRYPTO/4h/<SYMBOL>_4h.csv with columns:
open_time, close_time, Open, High, Low, Close, Volume
Source: https://api.binance.com/api/v3/klines (spot; matches the spot-source
daily caches already in data/cache/ooshunt/).
"""
import csv, os, sys, time, urllib.request

BASE = "https://api.binance.com/api/v3/klines"
REPO = r"C:\Users\zerou\fte_repo"
OUT = os.path.join(REPO, "data", "cache", "ooshunt", "CRYPTO", "4h")
SYMBOLS = ["BTCUSDT", "DOGEUSDT", "SHIBUSDT", "PEPEUSDT"]

if __name__ == "__main__":
    import json
    os.makedirs(OUT, exist_ok=True)
    report = {}
    for sym in SYMBOLS:
        cur, rows = 0, []
        while True:
            url = f"{BASE}?symbol={sym}&interval=4h&startTime={cur}&limit=1000"
            batch = None
            for attempt in range(6):
                try:
                    with urllib.request.urlopen(url, timeout=30) as r:
                        batch = json.load(r)
                    break
                except Exception as e:
                    if attempt == 5:
                        raise
                    time.sleep(2 * (attempt + 1))
            if not batch:
                break
            rows.extend(batch)
            cur = batch[-1][6] + 1  # closeTime + 1 ms
            if len(batch) < 1000:
                break
            time.sleep(0.12)
        # dedupe by open time, sort
        seen = {}
        for k in rows:
            seen[k[0]] = k
        ks = sorted(seen.values())
        path = os.path.join(OUT, f"{sym}_4h.csv")
        with open(path, "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["open_time", "close_time", "Open", "High", "Low", "Close", "Volume"])
            for k in ks:
                w.writerow([k[0], k[6], k[1], k[2], k[3], k[4], k[5]])
        def ms2s(ms):
            return time.strftime("%Y-%m-%d %H:%M", time.gmtime(ms / 1000))
        report[sym] = {"ok": True, "rows": len(ks),
                       "start": ms2s(ks[0][0]) + " UTC",
                       "end": ms2s(ks[-1][6]) + " UTC"}
        print(sym, report[sym], flush=True)
        time.sleep(0.2)
    with open(os.path.join(OUT, "fetch_report.json"), "w") as f:
        json.dump({"fetched_at": time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime()),
                   "source": "binance spot klines 4h", "symbols": report}, f, indent=2)
    print("done")
