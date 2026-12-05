#!/usr/bin/env python3
"""Fetch & cache daily OHLCV for OOS-hunt universes.
Sources: yfinance (equity/etf/forex/commodity/futures/bond), Binance (crypto/memecoin).
Caches to data/cache/ooshunt/<CLASS>/<SYMBOL>.csv (Date,Open,High,Low,Close,Volume).
"""
import os, sys, time, csv, datetime, json
import yfinance as yf
import requests

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CACHE = os.path.join(ROOT, "data", "cache", "ooshunt")
os.makedirs(CACHE, exist_ok=True)

START = "2010-01-01"

UNIVERSES = {
    "EQUITY": ["SPY","QQQ","DIA","IWM","MDY","EEM","EFA","GLD","SLV","TLT","HYG","LQD",
               "XLE","XLF","XLV","XLI","XLY","XLP","XLU","XLK","XLB","VNQ","SMH","ARKK",
               "UUP","FXE","EWJ","FXI","EWZ","RSX","TAN","IBB","XBI","GDX","USO","UNG"],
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

def save_csv(path, rows, cols):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(cols)
        w.writerows(rows)

def fetch_yf(symbol):
    try:
        df = yf.download(symbol, start=START, interval="1d", progress=False, auto_adjust=True,
                         threads=False)
        if df is None or df.empty:
            return None
        if isinstance(df.columns, type(MultiIndex := __import__('pandas').MultiIndex)):
            df.columns = df.columns.get_level_values(0)
        df = df.reset_index()
        rows = []
        for _, r in df.iterrows():
            d = r["Date"]
            if hasattr(d, "strftime"):
                d = d.strftime("%Y-%m-%d")
            rows.append([d, r["Open"], r["High"], r["Low"], r["Close"], r["Volume"]])
        return rows
    except Exception as e:
        print("  yf ERR", symbol, e)
        return None

def main():
    start_ms = int(datetime.datetime(2017, 8, 17).timestamp() * 1000)
    end_ms = int(datetime.datetime.now().timestamp() * 1000)
    for cls, syms in UNIVERSES.items():
        d = os.path.join(CACHE, cls)
        os.makedirs(d, exist_ok=True)
        for s in syms:
            p = os.path.join(d, s.replace("=", "_") + ".csv")
            if os.path.exists(p):
                continue
            rows = fetch_yf(s)
            if rows:
                save_csv(p, rows, ["Date","Open","High","Low","Close","Volume"])
                print("yf", cls, s, len(rows))
            else:
                print("yf MISS", cls, s)
            time.sleep(0.15)
    for cls, syms in BINANCE.items():
        d = os.path.join(CACHE, cls)
        os.makedirs(d, exist_ok=True)
        for s in syms:
            p = os.path.join(d, s + ".csv")
            if os.path.exists(p):
                continue
            try:
                klines = binance_klines(s, start_ms, end_ms)
                rows = []
                for k in klines:
                    rows.append([datetime.datetime.utcfromtimestamp(k[0]/1000).strftime("%Y-%m-%d"),
                                 k[1], k[2], k[3], k[4], k[5]])
                save_csv(p, rows, ["Date","Open","High","Low","Close","Volume"])
                print("binance", cls, s, len(rows))
            except Exception as e:
                print("binance ERR", cls, s, e)
    print("DONE cache at", CACHE)

if __name__ == "__main__":
    main()
