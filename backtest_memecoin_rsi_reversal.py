#!/usr/bin/env python3
"""
MEMECOIN RSI reversal backtest (PAPER ONLY).

Rule: RSI14 > 80 -> SHORT for 3 trading days; RSI14 < 20 -> LONG for 3 trading days.
Universe: DOGE-USD, SHIB-USD (yfinance daily close, 2020-01-01 -> present).
Cost: 50 bps per side (100 bps round trip).
Writes: reports/memecoin_rsi_reversal_ledger.json
"""
import json
import os
import sys
import warnings

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")

ROOT = "/home/eaguiar2015/findtorontoevents_antigravity.ca"
SYMBOLS = ["DOGE-USD", "SHIB-USD"]
START = "2020-01-01"
RSI_N = 14
OVB = 80.0
OVS = 20.0
HOLD = 3
COST_PER_SIDE = 0.005  # 50 bps
RT_COST = 2 * COST_PER_SIDE


def rsi_wilder(close: pd.Series, period: int = 14) -> pd.Series:
    delta = close.diff()
    gain = delta.clip(lower=0.0)
    loss = -delta.clip(upper=0.0)
    avg_gain = gain.ewm(alpha=1.0 / period, min_periods=period, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1.0 / period, min_periods=period, adjust=False).mean()
    rs = avg_gain / avg_loss.replace(0.0, np.nan)
    out = 100.0 - 100.0 / (1.0 + rs)
    return out.fillna(50.0)


def backtest_symbol(df: pd.DataFrame, symbol: str) -> list:
    sub = df[df["symbol"] == symbol].sort_index().reset_index(drop=True)
    sub = sub.dropna(subset=["close"])
    if len(sub) < RSI_N + HOLD + 5:
        return []
    sub["rsi"] = rsi_wilder(sub["close"], RSI_N)
    trades = []
    i = 0
    n = len(sub)
    while i < n:
        r = sub["rsi"].iloc[i]
        pos = None
        if r > OVB:
            pos = "SHORT"
        elif r < OVS:
            pos = "LONG"
        if pos is None:
            i += 1
            continue
        j = i + HOLD
        if j >= n:
            break
        entry_px = float(sub["close"].iloc[i])
        exit_px = float(sub["close"].iloc[j])
        if pos == "LONG":
            gross = exit_px / entry_px - 1.0
        else:
            gross = entry_px / exit_px - 1.0
        net = gross - RT_COST
        trades.append({
            "symbol": symbol,
            "side": pos,
            "position": pos,
            "entry_date": str(sub["date"].iloc[i].date()),
            "exit_date": str(sub["date"].iloc[j].date()),
            "entry_price": round(entry_px, 8),
            "exit_price": round(exit_px, 8),
            "gross_return": round(gross, 8),
            "net_return": round(net, 8),
            "rsi_entry": round(float(r), 2),
            "cost_bps_rt": int(round(RT_COST * 1e4)),
        })
        i = j + 1  # flat after exit; next signal evaluated next day
    return trades


def stats(trades: list) -> dict:
    nets = np.array([t["net_return"] for t in trades])
    n = len(nets)
    if n == 0:
        return {"n": 0}
    mean = float(nets.mean())
    var = float(nets.var(ddof=1)) if n > 1 else 0.0
    t_iid = float(mean / np.sqrt(var / n)) if n > 1 and var > 0 else None
    # clustered by entry date
    d = pd.DataFrame(trades)
    day_means = d.groupby("entry_date")["net_return"].mean().values
    mu = day_means.mean()
    v = day_means.var(ddof=1) if len(day_means) > 1 else 0.0
    t_cl = float(mu / np.sqrt(v / len(day_means))) if len(day_means) > 1 and v > 0 else None
    wins = nets[nets > 0].sum()
    losses = -nets[nets <= 0].sum()
    pf = float(wins / losses) if losses > 0 else (None if wins == 0 else float("inf"))
    return {
        "n": n,
        "mean": mean,
        "t_iid": t_iid,
        "t_clustered": t_cl,
        "pf": pf,
        "wr": float((nets > 0).mean()),
        "n_clusters": int(len(day_means)),
        "total_net": float(nets.sum()),
    }


def main():
    import yfinance as yf

    raw = yf.download(SYMBOLS, start=START, interval="1d", auto_adjust=True,
                      progress=False, threads=True)
    if isinstance(raw.columns, pd.MultiIndex):
        close = raw["Close"]
        data = close.stack(future_stack=True).reset_index()
        data.columns = ["date", "symbol", "close"]
    else:
        data = raw[["Close"]].rename(columns={"Close": "close"}).reset_index()
        data.columns = ["date", "close"]
        data.insert(1, "symbol", SYMBOLS[0])
    data["date"] = pd.to_datetime(data["date"])

    all_trades = []
    for sym in SYMBOLS:
        tr = backtest_symbol(data, sym)
        all_trades.extend(tr)
        print(f"{sym}: {len(tr)} trades")

    all_trades.sort(key=lambda t: (t["entry_date"], t["symbol"]))
    st = stats(all_trades)
    print("POOLED STATS:", json.dumps(st, indent=2))

    os.makedirs(os.path.join(ROOT, "reports"), exist_ok=True)
    ledger_path = os.path.join(ROOT, "reports", "memecoin_rsi_reversal_ledger.json")
    with open(ledger_path, "w") as fh:
        json.dump({
            "strategy": "memecoin_rsi_reversal",
            "agent": "hermes-desktop",
            "protocol": "strategy-record/v1",
            "data_kind": "BACKTEST-DAILY",
            "universe": SYMBOLS,
            "period": f"{START} -> present",
            "rule": f"RSI{RSI_N} > {OVB:.0f} SHORT {HOLD}d; RSI{RSI_N} < {OVS:.0f} LONG {HOLD}d",
            "cost_bps_per_side": int(round(COST_PER_SIDE * 1e4)),
            "stats": st,
            "trades": all_trades,
        }, fh, indent=2)
    print("wrote", ledger_path, "trades:", len(all_trades))


if __name__ == "__main__":
    main()
