#!/usr/bin/env python3
"""
crypto_proactive_ethbtc_ratio_mr.py
ETH/BTC ratio mean-reversion backtest (PAPER ONLY).

Rule: 30d z-score of the ETH-USD/BTC-USD close ratio.
  z > +2  -> long BTC / short ETH (ratio expected to revert down)
  z < -2  -> long ETH / short BTC (ratio expected to revert up)
Hold 14 trading days. Sequential, non-overlapping positions (no new
entry while a position is open). Cost 0.05 bps per side (optimistic for
crypto, consistent with hub convention): each leg pays 2x0.05bps RT,
so a 2-leg pair pays 0.2 bps round-trip.

Window: signals only on/after 2020-01-01 through 2026-12-05.
Data: yfinance daily adjusted close/OHLC (auto_adjust=True).

Output: reports/crypto_proactive_ethbtc_ratio_mr_ledger.json
"""
import json
import math
import sys
from datetime import date

import numpy as np
import pandas as pd
import yfinance as yf

START = "2020-01-01"
END = "2026-12-05"
FETCH_START = "2019-06-01"  # warmup before window
Z_THRESH = 2.0
Z_WIN = 30
HOLD = 14
COST_BPS_SIDE = 0.05
RT_COST = 0.0002  # 4 legs * 0.05 bps = 0.2 bps for a 2-leg pair


def fetch(ticker):
    df = yf.download(ticker, start=FETCH_START, end=END, progress=False, auto_adjust=True)
    if hasattr(df.columns, "nlevels") and df.columns.nlevels > 1:
        df.columns = [c[0] for c in df.columns]
    df = df[["Open", "Close"]].dropna()
    df.index = pd.to_datetime(df.index)
    return df


def cluster_t(returns, groups):
    """Entry-date cluster-robust t-stat (CRVE, manual)."""
    n = len(returns)
    mean = float(np.mean(returns))
    e = np.asarray(returns) - mean
    gdf = pd.DataFrame({"e": e, "g": groups})
    S = float((gdf.groupby("g")["e"].sum() ** 2).sum())
    var_clust = S / (n * n)
    return mean / math.sqrt(var_clust) if var_clust > 0 else 0.0


def main():
    btc = fetch("BTC-USD")
    eth = fetch("ETH-USD")
    idx = btc.index.intersection(eth.index)
    btc = btc.loc[idx]
    eth = eth.loc[idx]

    ratio = eth["Close"] / btc["Close"]
    roll_mean = ratio.rolling(Z_WIN).mean()
    roll_std = ratio.rolling(Z_WIN).std()
    z = (ratio - roll_mean) / roll_std

    n = len(idx)
    trades = []
    i = 0
    # advance to first day in the window (need close data for signal)
    while i < n and idx[i].date() < date.fromisoformat(START):
        i += 1
    next_allowed = i  # first index at which a new entry may be opened
    while next_allowed + HOLD + 1 < n:
        i = next_allowed
        if i + HOLD + 1 >= n:
            break
        zv = z.iloc[i]
        if pd.isna(zv) or abs(zv) < Z_THRESH:
            next_allowed = i + 1
            continue
        long_btc = zv > 0  # z>+2 -> long BTC / short ETH
        ei = i + 1
        xi = i + HOLD
        if xi >= n:
            break
        e_btc = float(btc["Open"].iloc[ei])
        x_btc = float(btc["Close"].iloc[xi])
        e_eth = float(eth["Open"].iloc[ei])
        x_eth = float(eth["Close"].iloc[xi])
        r_btc = x_btc / e_btc - 1.0
        r_eth = x_eth / e_eth - 1.0
        gross = r_btc - r_eth if long_btc else r_eth - r_btc
        net = gross - RT_COST
        trades.append({
            "entry_date": str(idx[ei].date()),
            "exit_date": str(idx[xi].date()),
            "side": "LONG_BTC_SHORT_ETH" if long_btc else "LONG_ETH_SHORT_BTC",
            "net_pct": round(net * 100.0, 6),
            "gross_pct": round(gross * 100.0, 6),
            "entry_btc": round(e_btc, 4),
            "exit_btc": round(x_btc, 4),
            "entry_eth": round(e_eth, 4),
            "exit_eth": round(x_eth, 4),
            "z_entry": round(float(zv), 3),
            "cost_bps_rt": 0.2,
            "tier": "BACKTEST",
        })
        next_allowed = xi + 1

    if not trades:
        print("NO TRADES")
        sys.exit(1)

    nets = np.array([t["net_pct"] for t in trades]) / 100.0
    n_tr = len(nets)
    mean_dec = float(np.mean(nets))
    std = float(np.std(nets, ddof=1))
    mean = mean_dec * 100.0
    t_iid = mean_dec / (std / math.sqrt(n_tr)) if std > 0 else 0.0
    t_cl = cluster_t(nets, [t["entry_date"] for t in trades])
    pos = nets[nets > 0].sum()
    neg = -nets[nets < 0].sum()
    pf = (pos / neg) if neg > 0 else float("inf")
    sharpe = (mean_dec / std) * math.sqrt(252) if std > 0 else 0.0
    wr = float((nets > 0).mean())
    eq = np.cumprod(1.0 + nets)
    peak = np.maximum.accumulate(eq)
    dd = eq / peak - 1.0
    maxdd = float(dd.min()) * 100.0

    stats = {
        "n": n_tr,
        "mean_pct": round(mean, 5),
        "mean_net_pct": round(mean, 5),
        "t": round(t_cl, 3),
        "t_iid": round(t_iid, 3),
        "PF": round(pf, 3) if math.isfinite(pf) else None,
        "Sharpe": round(sharpe, 3),
        "maxDD_pct": round(maxdd, 3),
        "win_rate": round(wr, 4),
        "avg_hold_days": HOLD,
        "cost_bps_rt": 0.2,
        "window": f"{START} to {END}",
    }

    ledger = {
        "id": "HERMES-CRYPTO-ETHBTC-RATIO-MR",
        "name": "ETH/BTC ratio 30d z-score mean reversion",
        "asset_class": "CRYPTO",
        "side": "BOTH",
        "rule": (
            "30d z-score of ETH/BTC close ratio: z>+2 -> long BTC/short ETH, "
            "z<-2 -> long ETH/short BTC; 14d hold; sequential non-overlapping; "
            "cost 0.05bps/side (0.2bps RT per pair). PAPER ONLY."
        ),
        "data_source": "yfinance BTC-USD/ETH-USD daily (auto_adjust)",
        "data_kind": "BACKTEST-DAILY",
        "code_path": "crypto_proactive_ethbtc_ratio_mr.py",
        "stats": stats,
        "trades": trades,
    }
    out = "reports/crypto_proactive_ethbtc_ratio_mr_ledger.json"
    with open(out, "w") as f:
        json.dump(ledger, f, indent=1)
    print(json.dumps({"id": ledger["id"], "stats": stats}, indent=1))
    print("ledger written:", out)


if __name__ == "__main__":
    main()
