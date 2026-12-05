#!/usr/bin/env python3
"""
crypto_proactive_alt_momentum.py
Altcoin cross-sectional momentum backtest (PAPER ONLY).

Universe: SOL-USD, AVAX-USD, LINK-USD, XRP-USD, DOGE-USD.
Weekly (every 7 trading days) rebalance: at the close of the rebalance
day, rank assets by trailing 14d return; LONG the top-1, SHORT the
bottom-1 (dollar-neutral pair); enter next day open, hold 7 days, exit
at close. Cost 0.05 bps per side (optimistic for crypto, hub
convention): 4 legs x 0.05 bps = 0.2 bps round-trip.

Window: 2020-01-01 to 2026-12-05.
Data: yfinance daily OHLC (auto_adjust=True).
Output: reports/crypto_proactive_alt_momentum_ledger.json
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
FETCH_START = "2019-06-01"
UNIVERSE = ["SOL-USD", "AVAX-USD", "LINK-USD", "XRP-USD", "DOGE-USD"]
RET_WIN = 14
HOLD = 7
STEP = 7
RT_COST = 0.0002  # 4 legs * 0.05 bps


def fetch(ticker):
    df = yf.download(ticker, start=FETCH_START, end=END, progress=False, auto_adjust=True)
    if hasattr(df.columns, "nlevels") and df.columns.nlevels > 1:
        df.columns = [c[0] for c in df.columns]
    df = df[["Open", "Close"]].dropna()
    df.index = pd.to_datetime(df.index)
    return df


def cluster_t(returns, groups):
    n = len(returns)
    mean = float(np.mean(returns))
    e = np.asarray(returns) - mean
    gdf = pd.DataFrame({"e": e, "g": groups})
    S = float((gdf.groupby("g")["e"].sum() ** 2).sum())
    var_clust = S / (n * n)
    return mean / math.sqrt(var_clust) if var_clust > 0 else 0.0


def main():
    master = fetch("BTC-USD")  # full-coverage date axis
    closes = {}
    opens = {}
    for tk in UNIVERSE:
        d = fetch(tk)
        closes[tk] = d["Close"].reindex(master.index).ffill()
        opens[tk] = d["Open"].reindex(master.index).ffill()

    idx = master.index
    n = len(idx)
    trades = []
    # find first index where signal window begins (>= START and >= RET_WIN bars in)
    i = 0
    while i < n and (idx[i].date() < date.fromisoformat(START) or i < RET_WIN):
        i += 1
    while i + HOLD < n:
        # trailing 14d return at close of i
        rets = {}
        for tk in UNIVERSE:
            c_cur = float(closes[tk].iloc[i])
            c_prev = float(closes[tk].iloc[i - RET_WIN])
            if c_prev > 0 and not math.isnan(c_cur) and not math.isnan(c_prev):
                rets[tk] = c_cur / c_prev - 1.0
        if len(rets) >= 3:
            ranked = sorted(rets.items(), key=lambda kv: kv[1], reverse=True)
            top = ranked[0][0]
            bot = ranked[-1][0]
            if top != bot:
                ei = i + 1
                xi = i + HOLD
                if xi >= n:
                    break
                e_top = float(opens[top].iloc[ei])
                x_top = float(closes[top].iloc[xi])
                e_bot = float(opens[bot].iloc[ei])
                x_bot = float(closes[bot].iloc[xi])
                r_top = x_top / e_top - 1.0
                r_bot = x_bot / e_bot - 1.0
                gross = r_top - r_bot
                net = gross - RT_COST
                trades.append({
                    "entry_date": str(idx[ei].date()),
                    "exit_date": str(idx[xi].date()),
                    "long": top,
                    "short": bot,
                    "long_ret14_pct": round(rets[top] * 100.0, 3),
                    "short_ret14_pct": round(rets[bot] * 100.0, 3),
                    "net_pct": round(net * 100.0, 6),
                    "gross_pct": round(gross * 100.0, 6),
                    "entry_long_px": round(e_top, 6),
                    "exit_long_px": round(x_top, 6),
                    "entry_short_px": round(e_bot, 6),
                    "exit_short_px": round(x_bot, 6),
                    "cost_bps_rt": 0.2,
                    "tier": "BACKTEST",
                })
        i += STEP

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
        "universe": UNIVERSE,
    }

    ledger = {
        "id": "HERMES-CRYPTO-ALT-CROSS-MOM",
        "name": "Altcoin cross-sectional momentum (top-1 long / bottom-1 short)",
        "asset_class": "CRYPTO",
        "side": "BOTH",
        "rule": (
            "Weekly rebalance over SOL/AVAX/LINK/XRP/DOGE: rank by trailing 14d "
            "return, long top-1 / short bottom-1 dollar-neutral; enter next open, "
            "7d hold; cost 0.05bps/side (0.2bps RT). PAPER ONLY."
        ),
        "data_source": "yfinance SOL/AVAX/LINK/XRP/DOGE-USD daily (auto_adjust)",
        "data_kind": "BACKTEST-DAILY",
        "code_path": "crypto_proactive_alt_momentum.py",
        "stats": stats,
        "trades": trades,
    }
    out = "reports/crypto_proactive_alt_momentum_ledger.json"
    with open(out, "w") as f:
        json.dump(ledger, f, indent=1)
    print(json.dumps({"id": ledger["id"], "stats": stats}, indent=1))
    print("ledger written:", out)


if __name__ == "__main__":
    main()
