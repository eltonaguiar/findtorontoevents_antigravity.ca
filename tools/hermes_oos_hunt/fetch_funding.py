#!/usr/bin/env python3
"""Fetch Binance USDT-M perpetual funding rates + current premiumIndex.

Symbols: BTC/ETH/SOL/BNB (USDT). Pulls full history via paginated
/fapi/v1/fundingRate (limit=1000) and caches to
data/cache/ooshunt/CRYPTO/funding_<SYM>.csv with columns:
  Date (UTC, funding time), fundingRate (decimal per 8h), funding_8h_pct.

Also records current premiumIndex for each symbol (mark price, last funding
rate, next funding time).
"""
import os, sys, time, json, datetime
import requests

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CACHE = os.path.join(ROOT, "data", "cache", "ooshunt", "CRYPTO")
BASE = "https://fapi.binance.com"
SYMS = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "BNBUSDT"]

EPOCH_2019 = 1546300800000  # 2019-01-01 UTC ms (before all USDT-M perps existed)

def fetch_funding(symbol, max_calls=60):
    rows = []
    start = EPOCH_2019  # epoch ms
    now = int(time.time() * 1000)
    seen = set()
    for _ in range(max_calls):
        url = f"{BASE}/fapi/v1/fundingRate"
        params = {"symbol": symbol, "startTime": start, "limit": 1000}
        r = requests.get(url, params=params, timeout=30)
        r.raise_for_status()
        batch = r.json()
        if not batch:
            break
        for rec in batch:
            ts = rec["fundingTime"]
            if ts not in seen:
                seen.add(ts)
                rows.append(rec)
        last = batch[-1]["fundingTime"]
        if len(batch) < 1000 or last >= now:
            break
        start = last + 1
        time.sleep(0.15)
    rows.sort(key=lambda x: x["fundingTime"])
    return rows

def fetch_premium(symbol):
    r = requests.get(f"{BASE}/fapi/v1/premiumIndex", params={"symbol": symbol}, timeout=30)
    r.raise_for_status()
    return r.json()

def main():
    report = {}
    os.makedirs(CACHE, exist_ok=True)
    for sym in SYMS:
        rows = fetch_funding(sym)
        if not rows:
            report[sym] = {"ok": False, "rows": 0}
            continue
        out = []
        for r0 in rows:
            dt = datetime.datetime.fromtimestamp(r0["fundingTime"] / 1000, tz=datetime.timezone.utc)
            rate = float(r0["fundingRate"])
            out.append([dt.strftime("%Y-%m-%d %H:%M:%S"), rate, rate * 100.0])
        out.sort(key=lambda x: x[0])
        path = os.path.join(CACHE, f"funding_{sym}.csv")
        with open(path, "w", encoding="utf-8") as f:
            f.write("Date,fundingRate,funding_8h_pct\n")
            for row in out:
                f.write(f"{row[0]},{row[1]:.8f},{row[2]:.6f}\n")
        d0 = datetime.datetime.fromtimestamp(rows[0]["fundingTime"] / 1000, tz=datetime.timezone.utc)
        d1 = datetime.datetime.fromtimestamp(rows[-1]["fundingTime"] / 1000, tz=datetime.timezone.utc)
        try:
            prem = fetch_premium(sym)
            prem_info = {"markPrice": float(prem["markPrice"]),
                         "lastFundingRate": float(prem["lastFundingRate"]),
                         "nextFundingTime": prem["nextFundingTime"]}
        except Exception as e:
            prem_info = {"error": str(e)}
        report[sym] = {"ok": True, "rows": len(rows),
                       "date_start": d0.strftime("%Y-%m-%d"),
                       "date_end": d1.strftime("%Y-%m-%d"),
                       "premium": prem_info}
        print(f"{sym}: {len(rows)} rows {d0:%Y-%m-%d} -> {d1:%Y-%m-%d} premium={prem_info}")
    with open(os.path.join(CACHE, "funding_fetch_report.json"), "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)

if __name__ == "__main__":
    main()
