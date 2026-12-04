#!/usr/bin/env python3
"""Fast filler: Yahoo chart2 API + Binance for any missing ooshunt series."""
import os, time, csv, datetime, json
import requests

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CACHE = os.path.join(ROOT, "data", "cache", "ooshunt")
START_TS = int(datetime.datetime(2010, 1, 1).timestamp())
NOW_TS = int(datetime.datetime.now().timestamp())

YAHOO = {
    "EQUITY": ["SPY","QQQ","DIA","IWM","MDY","EEM","EFA","GLD","SLV","TLT","HYG","LQD",
               "XLE","XLF","XLV","XLI","XLY","XLP","XLU","XLK","XLB","VNQ","SMH","ARKK",
               "UUP","FXE","EWJ","FXI","EWZ","TAN","IBB","XBI","GDX","USO","UNG"],
    "ETF": ["SPY","QQQ","IWM","DIA","EEM","EFA","GLD","SLV","TLT","HYG","LQD","AGG","TIP",
            "EMB","PCY","BWX","IGOV","EDV","ZROZ","TMF","VNQ","SMH","XLE","XLF","XLV","XLI",
            "XLY","XLP","XLU","XLK","XLB","REET","PFF","USO","UNG","DBA","DBC"],
    "FOREX": ["EURUSD=X","GBPUSD=X","USDJPY=X","AUDUSD=X","USDCAD=X","NZDUSD=X","USDCHF=X",
              "EURGBP=X","EURJPY=X","GBPJPY=X","EURCHF=X"],
    "COMMODITY": ["GC=F","SI=F","CL=F","BZ=F","NG=F","HG=F","PL=F","PA=F","ZW=F","ZC=F",
                  "ZS=F","ZM=F","ZL=F","KC=F","CT=F","CC=F","SB=F","OJ=F"],
    "BOND": ["TLT","IEF","SHY","LQD","HYG","AGG","BND","TIP","MBB","EMB","PCY","BWX",
             "IGOV","EDV","ZROZ","TMF","TMV"],
    "FUTURES": ["ES=F","NQ=F","YM=F","RTY=F","ZN=F","ZB=F","ZF=F","ZT=F","CL=F","NG=F",
                "GC=F","SI=F","HG=F","ZC=F","ZS=F","ZW=F","PL=F","PA=F"],
}
BINANCE = {
    "CRYPTO": ["BTCUSDT","ETHUSDT","SOLUSDT","BNBUSDT","XRPUSDT","ADAUSDT","DOGEUSDT",
               "AVAXUSDT","LINKUSDT","DOTUSDT","LTCUSDT"],
    "MEMECOIN": ["DOGEUSDT","SHIBUSDT","PEPEUSDT","FLOKIUSDT","BONKUSDT"],
}

HDR = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}

def yahoo(symbol):
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{requests.utils.quote(symbol)}"
    r = requests.get(url, params={"period1": START_TS, "period2": NOW_TS,
                                   "interval": "1d", "events": "history"}, timeout=30,
                     headers=HDR)
    if r.status_code != 200:
        return None
    j = r.json()
    res = j.get("chart", {}).get("result")
    if not res:
        return None
    res = res[0]
    ts = res.get("timestamp") or []
    q = res["indicators"]["quote"][0]
    rows = []
    for i, t in enumerate(ts):
        o, h, l, c, v = q["open"][i], q["high"][i], q["low"][i], q["close"][i], q["volume"][i]
        if o is None or c is None:
            continue
        rows.append([datetime.datetime.utcfromtimestamp(t).strftime("%Y-%m-%d"),
                     o, h, l, c, v if v is not None else 0])
    return rows

def binance_klines(symbol, start_ms, end_ms):
    out = []
    cur = start_ms
    while cur < end_ms:
        r = requests.get("https://api.binance.com/api/v3/klines",
                         params={"symbol": symbol, "interval": "1d", "startTime": cur,
                                 "endTime": end_ms, "limit": 1000}, timeout=30)
        r.raise_for_status()
        rows = r.json()
        if not rows:
            break
        for k in rows:
            out.append(k)
        cur = rows[-1][0] + 1
        if len(rows) < 1000:
            break
    return out

def save_csv(path, rows):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["Date","Open","High","Low","Close","Volume"])
        w.writerows(rows)

def main():
    n = 0
    for cls, syms in YAHOO.items():
        d = os.path.join(CACHE, cls); os.makedirs(d, exist_ok=True)
        for s in syms:
            p = os.path.join(d, s.replace("=", "_") + ".csv")
            if os.path.exists(p):
                continue
            rows = yahoo(s)
            if rows and len(rows) > 200:
                save_csv(p, rows); n += 1
                print("yahoo", cls, s, len(rows))
            else:
                print("yahoo MISS", cls, s, (len(rows) if rows else 0))
            time.sleep(0.2)
    start_ms = int(datetime.datetime(2017, 8, 17).timestamp() * 1000)
    end_ms = int(datetime.datetime.now().timestamp() * 1000)
    for cls, syms in BINANCE.items():
        d = os.path.join(CACHE, cls); os.makedirs(d, exist_ok=True)
        for s in syms:
            p = os.path.join(d, s + ".csv")
            if os.path.exists(p):
                continue
            try:
                kl = binance_klines(s, start_ms, end_ms)
                rows = [[datetime.datetime.utcfromtimestamp(k[0]/1000).strftime("%Y-%m-%d"),
                         k[1], k[2], k[3], k[4], k[5]] for k in kl]
                save_csv(p, rows); n += 1
                print("binance", cls, s, len(rows))
            except Exception as e:
                print("binance ERR", cls, s, e)
    print("filled", n, "series")

if __name__ == "__main__":
    main()
