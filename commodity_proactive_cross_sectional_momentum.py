#!/usr/bin/env python3
"""
COMMODITY cross-sectional momentum (ETF proxies), PAPER ONLY.

Universe: GLD (gold), SLV (silver), CPER (copper), USO (crude), DBA (agriculture).
Each 21 trading days: rank by trailing 63-trading-day return; long top-1, short bottom-1;
hold 21 trading days. Cost 0.05 bps/side (4 sides round trip = 0.2 bps).
Data: free yfinance ETF proxies (preferred over futures: no roll cost).
"""
import json
import os
import statistics
import numpy as np
import pandas as pd
import yfinance as yf

ROOT = os.path.dirname(os.path.abspath(__file__))
UNIVERSE = ["GLD", "SLV", "CPER", "USO", "DBA"]
START, END = "2020-01-01", "2026-12-31"
LOOKBACK, HOLD = 63, 21
COST_BPS_PER_SIDE = 0.05
COST_ROUND_TRIP = 4 * COST_BPS_PER_SIDE / 1e4  # 0.2 bps decimal

STRATEGY_ID = "COMMODITY_CROSS_SECTIONAL_MOMENTUM"
STRATEGY_NAME = "commodity_proactive_cross_sectional_momentum"

CACHE = os.path.join(ROOT, "data", "cache", "commodity_proactive_csm.csv")


def load_prices():
    if os.path.exists(CACHE):
        df = pd.read_csv(CACHE, index_col=0, parse_dates=True)
        df = df.apply(pd.to_numeric, errors="coerce")
    else:
        px = {}
        for tk in UNIVERSE:
            d = yf.download(tk, start=START, end=END, auto_adjust=True, progress=False)
            c = d["Close"]
            px[tk] = c.iloc[:, 0] if isinstance(c, pd.DataFrame) else c
        df = pd.DataFrame(px).dropna()
        os.makedirs(os.path.dirname(CACHE), exist_ok=True)
        df.to_csv(CACHE)
    return df


def main():
    px = load_prices()
    ret63 = px / px.shift(LOOKBACK) - 1.0
    dates = px.index
    trades = []
    i = LOOKBACK  # first index with a valid 63d return
    while i < len(dates):
        sig_date = dates[i]
        r = ret63.iloc[i]
        r = r.dropna()
        if len(r) < 2:
            i += 1
            continue
        s = r.sort_values()
        long_tk, short_tk = s.index[-1], s.index[0]
        if long_tk == short_tk:
            i += HOLD
            continue
        exit_i = i + HOLD
        if exit_i >= len(dates):
            break
        exit_date = dates[exit_i]
        entry_l = float(px[long_tk].iloc[i])
        exit_l = float(px[long_tk].iloc[exit_i])
        entry_s = float(px[short_tk].iloc[i])
        exit_s = float(px[short_tk].iloc[exit_i])
        long_ret = exit_l / entry_l - 1.0
        short_ret = exit_s / entry_s - 1.0
        gross = long_ret - short_ret  # dollar-neutral spread: $1 long, $1 short
        net = gross - COST_ROUND_TRIP
        trades.append({
            "entry_date": sig_date.strftime("%Y-%m-%d"),
            "exit_date": exit_date.strftime("%Y-%m-%d"),
            "entry_long_price": round(entry_l, 4),
            "exit_long_price": round(exit_l, 4),
            "entry_short_price": round(entry_s, 4),
            "exit_short_price": round(exit_s, 4),
            "gross_return": round(gross, 6),
            "net_return": round(net, 6),
            "net_pct": round(net * 100, 4),
            "cost": round(COST_ROUND_TRIP, 8),
            "position": f"long_{long_tk.lower()}_short_{short_tk.lower()}",
            "tier": "BACKTEST",
        })
        i += HOLD

    n = len(trades)
    nets = np.array([t["net_return"] for t in trades])
    mean = float(nets.mean())
    std = float(nets.std(ddof=1)) if n > 1 else 0.0
    t_iid = float(mean / (std / np.sqrt(n))) if std > 0 and n > 1 else 0.0
    # entry-date clustered t (clusters = unique entry dates; here all unique -> same as iid)
    grp = {}
    for t in trades:
        grp.setdefault(t["entry_date"], []).append(t["net_return"])
    cmeans = np.array([np.mean(v) for v in grp.values()])
    cstd = float(cmeans.std(ddof=1)) if len(cmeans) > 1 else 0.0
    t_clustered = float(cmeans.mean() / (cstd / np.sqrt(len(cmeans)))) if cstd > 0 and len(cmeans) > 1 else 0.0
    wins = nets[nets > 0]
    losses = nets[nets < 0]
    PF = float(wins.sum() / abs(losses.sum())) if len(losses) > 0 and losses.sum() != 0 else (float("inf") if len(wins) > 0 else 0.0)
    sharpe = float(mean / std) if std > 0 else 0.0
    win_rate = float((nets > 0).mean() * 100.0)
    eq = np.cumprod(1.0 + nets)
    peak = np.maximum.accumulate(eq)
    dd = eq / peak - 1.0
    maxdd = float(dd.min()) if len(dd) else 0.0

    stats = {
        "n": n,
        "mean_pct": round(mean * 100, 4),
        "t_iid": round(t_iid, 3),
        "t_clustered": round(t_clustered, 3),
        "PF": round(PF, 3),
        "Sharpe": round(sharpe, 3),
        "maxDD_pct": round(maxdd * 100, 3),
        "win_rate_pct": round(win_rate, 1),
    }
    ledger = {
        "strategy_id": STRATEGY_ID,
        "strategy_name": STRATEGY_NAME,
        "asset_class": "COMMODITY",
        "description": "Cross-sectional commodity momentum: each 21 trading days long top-1 / short bottom-1 of GLD/SLV/CPER/USO/DBA by trailing 63d return, 21d hold",
        "data_source": "free yfinance ETF proxies GLD/SLV/CPER/USO/DBA daily adjusted close (2020-2026), ETF proxies preferred over futures (no roll cost)",
        "data_kind": "BACKTEST-DAILY",
        "period": f"{START}..{END}",
        "rule": "Every 21 trading days: rank universe by trailing 63-trading-day return; long top-1 ETF, short bottom-1 ETF (dollar-neutral); hold 21 trading days. PAPER ONLY.",
        "cost_bps_per_side": COST_BPS_PER_SIDE,
        "cost_round_trip_bps": 4 * COST_BPS_PER_SIDE,
        "stats": stats,
        "trades": trades,
    }
    out = os.path.join(ROOT, "reports", f"{STRATEGY_NAME}_ledger.json")
    with open(out, "w") as f:
        json.dump(ledger, f, indent=1)
    print(json.dumps({k: stats[k] for k in ("n", "mean_pct", "t_iid", "t_clustered", "PF", "Sharpe", "maxDD_pct", "win_rate_pct")}, indent=1))
    print("ledger:", out)
    print("first trades:", json.dumps(trades[:3], indent=1))


if __name__ == "__main__":
    main()
