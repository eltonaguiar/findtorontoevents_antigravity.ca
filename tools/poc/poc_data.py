"""
poc_data.py — price data loaders for the strategy PoCs.

- yfinance for FX (pairs) and equities/ETFs/commodity futures
- Binance public REST for crypto klines
Normalises to a pandas DataFrame with columns: open, high, low, close, volume, t
(index: integer bar number). All data is resampled to the requested interval.
"""
import time
import pandas as pd
import urllib.request, json
from datetime import datetime

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/158.0.0.0 Safari/537.36"


def _yf(symbol, period="2y", interval="1d"):
    import yfinance as yf
    x = yf.download(symbol, period=period, interval=interval, progress=False,
                    auto_adjust=True)
    if x is None or len(x) == 0:
        raise RuntimeError(f"yfinance empty for {symbol}")
    if isinstance(x.columns, pd.MultiIndex):
        x.columns = x.columns.get_level_values(0)
    x = x.rename(columns=str.lower)
    for c in ("open", "high", "low", "close", "volume"):
        if c not in x.columns:
            x[c] = float("nan")
    x = x[["open", "high", "low", "close", "volume"]].dropna()
    x = x.reset_index()
    dcol = "date" if "date" in x.columns else ("Date" if "Date" in x.columns else None)
    if dcol:
        x["t"] = x[dcol].astype(str)
        x = x.drop(columns=[dcol])
    return x.reset_index(drop=True)


def _binance(symbol, interval="4h", limit=2000):
    url = ("https://api.binance.com/api/v3/klines?symbol=" + symbol +
           "&interval=" + interval + "&limit=" + str(limit))
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=30) as r:
        k = json.loads(r.read())
    rows = []
    for kl in k:
        rows.append((datetime.utcfromtimestamp(kl[0] / 1000.0).isoformat() + "Z",
                     float(kl[1]), float(kl[2]), float(kl[3]), float(kl[4]),
                     float(kl[5])))
    df = pd.DataFrame(rows, columns=["t", "open", "high", "low", "close", "volume"])
    return df.reset_index(drop=True)


def load(symbol, asset, interval="1d", period="2y"):
    """asset: 'fx' | 'crypto' | 'equity' | 'commodity' | 'etf'"""
    if asset == "crypto":
        return _binance(symbol, interval=interval if interval != "1d" else "1d")
    return _yf(symbol, period=period, interval=interval)


# representative instruments per class
UNIVERSE = {
    "fx": ["EURUSD=X", "GBPUSD=X", "USDJPY=X", "AUDUSD=X", "USDCAD=X",
           "NZDUSD=X", "USDCHF=X"],
    "fx_curated": ["EURUSD=X", "GBPUSD=X", "USDJPY=X", "AUDUSD=X", "USDCAD=X",
                   "NZDUSD=X", "USDCHF=X", "EURGBP=X", "GBPJPY=X", "CADJPY=X"],
    "commodity": ["GC=F", "SI=F", "CL=F", "NG=F", "HG=F", "ZW=F", "ZC=F"],
    "equity": ["AAPL", "MSFT", "NVDA", "GOOGL", "AMZN", "META", "TSLA"],
    "etf": ["SPY", "QQQ", "GLD", "TLT", "XLK", "IWM", "EEM"],
    "crypto": ["BTCUSDT", "ETHUSDT", "SOLUSDT", "BNBUSDT", "XRPUSDT",
               "DOGEUSDT", "ADAUSDT"],
}
