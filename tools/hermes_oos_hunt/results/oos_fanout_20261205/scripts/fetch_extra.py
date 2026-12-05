#!/usr/bin/env python3
"""Fetch extra free data series for the CRYPTO/MEMECOIN fix pass.

Writes ONLY into OUTDIR/cache_fix/ (never the repo cache):
  - BTCUSDT_1h.csv, ETHUSDT_1h.csv  (Binance public klines, completed 1h bars)
  - mcap_<coin>_daily.csv            (CoinGecko free market_cap daily charts)
  - dominance_proxy.csv              (BTC dominance proxy = BTC mcap / sum(top-N mcap))
"""
import os, sys, time, csv, json, datetime
import requests

OUTDIR = "C:/Users/zerou/AppData/Local/hermes/cache/scratch/oos_fanout_20261205"
CACHE_FIX = os.path.join(OUTDIR, "cache_fix")
os.makedirs(CACHE_FIX, exist_ok=True)

BINANCE = "https://api.binance.com/api/v3/klines"
CG = "https://api.coingecko.com/api/v3"

# top-10 by market cap for dominance proxy (mcap as of 2026-12)
DOMINANCE_COINS = {
    "bitcoin": "BTC",
    "ethereum": "ETH",
    "binancecoin": "BNB",
    "solana": "SOL",
    "ripple": "XRP",
    "cardano": "ADA",
    "dogecoin": "DOGE",
    "polkadot": "DOT",
    "litecoin": "LTC",
    "avalanche-2": "AVAX",
}

def get_json(url, params, retries=4):
    for i in range(retries):
        try:
            r = requests.get(url, params=params, timeout=40)
            if r.status_code == 200:
                return r.json()
            if r.status_code == 429:
                time.sleep(12 * (i + 1))
                continue
            # 5xx: backoff
            time.sleep(4 * (i + 1))
        except Exception as e:
            time.sleep(4 * (i + 1))
    raise RuntimeError(f"GET failed {url} {params}")

def fetch_binance_1h(symbol, out):
    start_ms = int(datetime.datetime(2017, 8, 17).timestamp() * 1000)
    end_ms = int(datetime.datetime.now().timestamp() * 1000)
    cur = start_ms
    rows = []
    while cur < end_ms:
        data = get_json(BINANCE, {"symbol": symbol, "interval": "1h",
                                  "startTime": cur, "endTime": end_ms, "limit": 1000})
        if not data:
            break
        for k in data:
            rows.append(k)
        if len(data) < 1000:
            break
        cur = data[-1][0] + 1
        time.sleep(0.12)
    # completed bars only: drop the current (still-forming) hour
    now = datetime.datetime.now(datetime.timezone.utc)
    this_hour = now.replace(minute=0, second=0, microsecond=0)
    with open(out, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["Date", "Open", "High", "Low", "Close", "Volume"])
        for k in rows:
            dt = datetime.datetime.utcfromtimestamp(k[0] / 1000)
            if dt >= this_hour.replace(tzinfo=None):
                continue
            w.writerow([dt.strftime("%Y-%m-%d %H:%M:%S"), k[1], k[2], k[3], k[4], k[5]])
    print(symbol, "1h", len(rows), "bars ->", out)

def fetch_cg_mcap(coin, sym):
    data = get_json(f"{CG}/coins/{coin}/market_chart",
                    {"vs_currency": "usd", "days": "max", "interval": "daily"})
    mcaps = data.get("market_caps", [])
    out = os.path.join(CACHE_FIX, f"mcap_{sym}_daily.csv")
    with open(out, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["Date", "market_cap_usd"])
        for ts, mc in mcaps:
            d = datetime.datetime.utcfromtimestamp(ts / 1000).strftime("%Y-%m-%d")
            w.writerow([d, mc])
    print(sym, "mcap", len(mcaps), "rows ->", out)
    return out

if __name__ == "__main__":
    fetch_binance_1h("BTCUSDT", os.path.join(CACHE_FIX, "BTCUSDT_1h.csv"))
    time.sleep(1)
    fetch_binance_1h("ETHUSDT", os.path.join(CACHE_FIX, "ETHUSDT_1h.csv"))
    time.sleep(1)
    mcap_files = {}
    for coin, sym in DOMINANCE_COINS.items():
        try:
            mcap_files[sym] = fetch_cg_mcap(coin, sym)
        except Exception as e:
            print("CG FAIL", coin, e)
        time.sleep(8)  # stay well under free rate limits

    # build dominance proxy
    dates = set()
    data = {}
    for sym, p in mcap_files.items():
        arr = []
        with open(p, newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                arr.append((row["Date"], float(row["market_cap_usd"])))
        data[sym] = dict(arr)
        dates |= set(arr)
    dates = sorted(dates)
    dom = os.path.join(CACHE_FIX, "dominance_proxy.csv")
    with open(dom, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["Date", "btc_mcap", "total_mcap", "btc_dom"])
        for d in dates:
            total = 0.0
            btc = None
            ok = True
            for sym, m in data.items():
                v = m.get(d)
                if v is None:
                    ok = False
                    break
                total += v
                if sym == "BTC":
                    btc = v
            if ok and btc is not None and total > 0:
                w.writerow([d, btc, total, btc / total])
    print("dominance proxy ->", dom)
    print("DONE")
