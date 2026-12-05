#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
bond_proactive_yieldtrend.py  (PAPER ONLY, BACKTEST-DAILY)
BOND: regime-conditioned duration.
Long TLT when the 10-year Treasury yield proxy (^TNX) is BELOW its 50-day SMA,
else flat. Signal at close t, entry/exit at that close. 5-day hold (time exit),
plus early exit if the regime flips bearish. Cost 0.05 bps/side (1e-5 rt fraction).
Window 2020-2026.
Writes reports/bond_proactive_yieldtrend_ledger.json and prints a stats JSON.
"""
import json
import os
import numpy as np
import pandas as pd

REPO = os.path.dirname(os.path.abspath(__file__))
HUB = os.path.join(REPO, "data", "cache", "hub_scan")
REPORTS = os.path.join(REPO, "reports")
START = "2020-01-01"
END = "2026-12-31"
COST_RT = 1e-5          # 0.05 bps/side * 2 sides
HOLD = 5
SMA_N = 50

STRATEGY_ID = "BOND_YIELD_TREND"
STRATEGY_NAME = "bond_proactive_yieldtrend"


def load_series(path, col="Adj Close", parse_dates=True):
    df = pd.read_csv(path, parse_dates=parse_dates)
    if "Date" in df.columns:
        df = df.set_index("Date")
    s = df[col]
    if isinstance(s, pd.DataFrame):      # MultiIndex safety
        s = s.iloc[:, 0]
    s = pd.to_numeric(s, errors="coerce").dropna()
    s.index = pd.to_datetime(s.index)
    return s


def load_tnx():
    """Load ^TNX from cache if present else yfinance, cache it."""
    p = os.path.join(HUB, "TNX_1d.csv")
    if os.path.exists(p):
        s = load_series(p)
    else:
        import yfinance as yf
        raw = yf.download("^TNX", start="2019-01-01", end=END,
                          progress=False, auto_adjust=False)
        close = raw["Adj Close"] if "Adj Close" in raw.columns else raw["Close"]
        if isinstance(close, pd.DataFrame):
            close = close.iloc[:, 0]
        close = close.dropna()
        close.index = pd.to_datetime(close.index)
        os.makedirs(HUB, exist_ok=True)
        out = pd.DataFrame({
            "Date": close.index.strftime("%Y-%m-%d"),
            "Adj Close": close.values,
            "close": close.values,
            "high": close.values,
            "low": close.values,
            "open": close.values,
            "volume": 0,
        })
        out.to_csv(p, index=False)
        s = close
    return s


def run():
    tlt_p = os.path.join(HUB, "TLT_1d.csv")
    tlt = load_series(tlt_p)
    tnx = load_tnx()

    common = tlt.index.intersection(tnx.index)
    df = pd.DataFrame({"tlt": tlt.reindex(common), "tnx": tnx.reindex(common)})
    df = df.dropna().sort_index()
    df = df.loc[START:]
    df["sma"] = df["tnx"].rolling(SMA_N, min_periods=SMA_N).mean()
    df["regime"] = df["tnx"] < df["sma"]

    dates = df.index
    px = df["tlt"].values
    reg = df["regime"].values
    n = len(df)

    trades = []
    i = 0
    while i < n:
        if bool(reg[i]) and not np.isnan(px[i]):
            entry_i = i
            entry_px = float(px[i])
            exit_i = None
            for k in range(1, HOLD + 1):
                j = i + k
                if j >= n:
                    break
                if not bool(reg[j]):
                    exit_i = j
                    break
                if k == HOLD:
                    exit_i = j
                    break
            if exit_i is None:
                break
            exit_px = float(px[exit_i])
            gross = exit_px / entry_px - 1.0
            net = gross - COST_RT
            trades.append({
                "entry_date": dates[entry_i].strftime("%Y-%m-%d"),
                "exit_date": dates[exit_i].strftime("%Y-%m-%d"),
                "entry_price": round(entry_px, 4),
                "exit_price": round(exit_px, 4),
                "gross_return": gross,
                "net_return": net,
                "net_pct": net * 100.0,
                "cost": COST_RT,
                "position": "long_tlt",
                "tier": "BACKTEST",
            })
            i = exit_i + 1
        else:
            i += 1

    stats = compute_stats(trades)

    ledger = {
        "strategy_id": STRATEGY_ID,
        "strategy_name": STRATEGY_NAME,
        "asset_class": "BOND",
        "description": "Regime-conditioned duration: long TLT when ^TNX (10y yield) is below its 50-day SMA, else flat; 5-day hold.",
        "data_source": "free yfinance ^TNX + TLT daily adjusted close (2020-2026)",
        "data_kind": "BACKTEST-DAILY",
        "period": f"{START}..{END}",
        "rule": "Signal at close t: if TNX close < TNX 50-day SMA, long TLT at that close; hold 5 trading days or until TNX rises above its 50-day SMA (whichever first). Flat otherwise. PAPER ONLY.",
        "cost_bps_per_side": 0.05,
        "cost_round_trip_bps": 0.1,
        "stats": stats,
        "trades": trades,
    }
    os.makedirs(REPORTS, exist_ok=True)
    out_p = os.path.join(REPORTS, f"{STRATEGY_NAME}_ledger.json")
    with open(out_p, "w") as f:
        json.dump(ledger, f, indent=1)
    print(json.dumps({"strategy": STRATEGY_NAME, "ledger": out_p,
                      "stats": stats}, indent=1))


def compute_stats(trades):
    if not trades:
        return {}
    nr = np.array([t["net_return"] for t in trades])
    net_pct = nr * 100.0
    n = len(nr)
    mean_pct = float(net_pct.mean())
    if n > 1:
        t_iid = float(net_pct.mean() / (net_pct.std(ddof=1) / np.sqrt(n)))
    else:
        t_iid = 0.0
    tr = pd.DataFrame(trades)
    cl = tr.groupby("entry_date")["net_pct"].mean()
    if len(cl) > 1:
        t_cl = float(cl.mean() / (cl.std(ddof=1) / np.sqrt(len(cl))))
    else:
        t_cl = 0.0
    pos = nr[nr > 0].sum()
    neg = -nr[nr < 0].sum()
    pf = float(pos / neg) if neg > 0 else float("inf")
    eq = np.cumprod(1.0 + nr)
    dd = eq / np.maximum.accumulate(eq) - 1.0
    maxdd = float(dd.min() * 100.0)
    wr = float((nr > 0).mean() * 100.0)
    sharpe = float(np.mean(nr) / np.std(nr, ddof=1) * np.sqrt(252)) if n > 1 else 0.0
    return {
        "n": int(n),
        "mean_pct": round(mean_pct, 4),
        "t_iid": round(t_iid, 3),
        "t_clustered": round(t_cl, 3),
        "PF": round(pf, 3),
        "Sharpe": round(sharpe, 3),
        "maxDD_pct": round(maxdd, 3),
        "win_rate_pct": round(wr, 2),
    }


if __name__ == "__main__":
    run()
