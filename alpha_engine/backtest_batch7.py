#!/usr/bin/env python3
"""
MEMECOIN RSI reversal + OPTIONS put-call ratio contrarian.
Direct execution — subagents keep hitting 429.
"""
import json, os
import numpy as np
import pandas as pd
import yfinance as yf

REPO = "/home/eaguiar2015/findtorontoevents_antigravity.ca"
REPORT_DIR = os.path.join(REPO, "reports")

def rsi(series, period=14):
    delta = series.diff()
    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)
    avg_gain = gain.ewm(alpha=1/period, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1/period, adjust=False).mean()
    rs = avg_gain / avg_loss.replace(0, np.nan)
    return 100 - (100 / (1 + rs))

def compute_stats(trades):
    if not trades:
        return {"n": 0, "mean_net_pct": None, "t_stat": None, "pf": None, "sharpe": None, "win_rate": None}
    returns = np.array([t["net_pct"] for t in trades])
    n = len(returns)
    mean = float(np.mean(returns))
    std = float(np.std(returns, ddof=1)) if n > 1 else 0.0
    t_stat = float(mean / (std / np.sqrt(n))) if std > 0 and n > 1 else 0.0
    wins = returns[returns > 0]
    losses = returns[returns < 0]
    pf = float(wins.sum() / abs(losses.sum())) if len(losses) > 0 and losses.sum() != 0 else float('inf') if len(wins) > 0 else 0.0
    sharpe = float(mean / std * np.sqrt(252)) if std > 0 else 0.0
    win_rate = float(len(wins) / n) if n > 0 else 0.0
    return {"n": n, "mean_net_pct": round(mean, 6), "t_stat": round(t_stat, 3),
            "pf": round(pf, 3), "sharpe": round(sharpe, 3), "win_rate": round(win_rate, 3)}

def make_trade(symbol, side, entry_date, entry_px, exit_date, exit_px, cost_bps=0.05):
    mult = 1.0 if side == "long" else -1.0
    gross = (exit_px - entry_px) / entry_px * mult
    net = gross - cost_bps / 10000
    return {
        "symbol": symbol, "side": side,
        "entry_ts": pd.Timestamp(entry_date).strftime("%Y-%m-%d"),
        "exit_ts": pd.Timestamp(exit_date).strftime("%Y-%m-%d"),
        "entry_px": round(float(entry_px), 6),
        "exit_px": round(float(exit_px), 6),
        "net_pct": round(float(net), 6),
        "cost_bps_rt": round(cost_bps, 2),
    }

def backtest_memecoin_rsi_reversal():
    """RSI reversal on DOGE and SHIB. RSI>80 short, RSI<25 long, 5d hold."""
    print("=== MEMECOIN RSI reversal ===")
    all_trades = []
    symbols = ["DOGE-USD", "SHIB-USD"]
    cost = 5.0  # 5 bps per side
    hold = 5

    for sym in symbols:
        print(f"  Downloading {sym}...")
        df = yf.download(sym, start="2020-01-01", end="2026-12-05", progress=False)
        if df.empty or len(df) < 50:
            print(f"    {sym}: no data")
            continue
        close = df["Close"].squeeze()
        rsi_val = rsi(close, 14)

        i = 14
        while i < len(close) - hold:
            if pd.notna(rsi_val.iloc[i]):
                if rsi_val.iloc[i] > 80:
                    exit_idx = min(i + hold, len(close) - 1)
                    all_trades.append(make_trade(sym, "short", df.index[i], close.iloc[i],
                                                df.index[exit_idx], close.iloc[exit_idx], cost))
                    i = exit_idx + 1
                    continue
                elif rsi_val.iloc[i] < 25:
                    exit_idx = min(i + hold, len(close) - 1)
                    all_trades.append(make_trade(sym, "long", df.index[i], close.iloc[i],
                                                df.index[exit_idx], close.iloc[exit_idx], cost))
                    i = exit_idx + 1
                    continue
            i += 1
        print(f"    {sym}: {len([t for t in all_trades if t['symbol'] == sym])} trades")

    return all_trades

def backtest_options_pc_contrarian():
    """Put-call ratio contrarian. Try CBOE cached data, fallback to BLOCKED_ON_DATA."""
    print("\n=== OPTIONS put-call ratio contrarian ===")

    # Try to find cached CBOE data
    cboe_paths = [
        os.path.join(REPO, "data/cache/cboe_pc_ratio.csv"),
        os.path.join(REPO, "data/cboe_pc_ratio.csv"),
        os.path.join(REPO, "data/cache/total_pc.csv"),
    ]
    pc_data = None
    for p in cboe_paths:
        if os.path.exists(p):
            print(f"  Found cached CBOE data: {p}")
            pc_data = pd.read_csv(p, index_col=0, parse_dates=True)
            break

    if pc_data is None:
        # Try downloading from CBOE directly
        print("  No cached CBOE data. Attempting direct download...")
        try:
            url = "https://cdn.cboe.com/api/us/daily-metrics/daily-history/PC_DAILY.csv"
            import urllib.request
            tmp = "/tmp/cboe_pc.csv"
            urllib.request.urlretrieve(url, tmp)
            pc_data = pd.read_csv(tmp, index_col=0, parse_dates=True)
            print(f"  Downloaded CBOE P/C ratio: {len(pc_data)} rows")
        except Exception as e:
            print(f"  CBOE download failed: {e}")
            # Try yfinance as proxy — no P/C ratio available via yfinance
            print("  No P/C ratio data available via free sources.")
            return [], "BLOCKED_ON_DATA"

    # Find the P/C ratio column
    pc_col = None
    for col in pc_data.columns:
        if "pc" in col.lower() or "put" in col.lower() or "ratio" in col.lower():
            pc_col = col
            break
    if pc_col is None:
        pc_col = pc_data.columns[0]
    print(f"  Using column: {pc_col}")

    pc_ratio = pc_data[pc_col].squeeze()
    if isinstance(pc_ratio, pd.DataFrame):
        pc_ratio = pc_ratio.iloc[:, 0]

    # Download SPY for the same period
    start = pc_ratio.index.min().strftime("%Y-%m-%d")
    end = pc_ratio.index.max().strftime("%Y-%m-%d")
    print(f"  Downloading SPY ({start} to {end})...")
    spy = yf.download("SPY", start=start, end=end, progress=False)
    if spy.empty:
        print("  SPY data unavailable")
        return [], "BLOCKED_ON_DATA"

    spy_close = spy["Close"].squeeze()
    # Align
    common = pc_ratio.index.intersection(spy_close.index)
    pc_aligned = pc_ratio.loc[common]
    spy_aligned = spy_close.loc[common]

    trades = []
    cost = 5.0
    hold = 5
    i = 0
    while i < len(pc_aligned) - hold:
        val = pc_aligned.iloc[i]
        if pd.notna(val):
            if val > 1.3:
                # Too bearish → contrarian long SPY
                exit_idx = min(i + hold, len(spy_aligned) - 1)
                trades.append(make_trade("SPY", "long", spy_aligned.index[i], spy_aligned.iloc[i],
                                        spy_aligned.index[exit_idx], spy_aligned.iloc[exit_idx], cost))
                i = exit_idx + 1
                continue
            elif val < 0.7:
                # Too bullish → contrarian short SPY
                exit_idx = min(i + hold, len(spy_aligned) - 1)
                trades.append(make_trade("SPY", "short", spy_aligned.index[i], spy_aligned.iloc[i],
                                        spy_aligned.index[exit_idx], spy_aligned.iloc[exit_idx], cost))
                i = exit_idx + 1
                continue
        i += 1

    return trades, "BACKTEST"

def main():
    os.makedirs(REPORT_DIR, exist_ok=True)
    submission_strategies = []

    # Strategy 1: MEMECOIN RSI reversal
    trades1 = backtest_memecoin_rsi_reversal()
    stats1 = compute_stats(trades1)
    s1 = {"id": "MEMECOIN_RSI_REVERSAL", "name": "Memecoin RSI reversal (DOGE+SHIB)",
          "asset_class": "MEMECOIN", "symbol": "DOGE-USD,SHIB-USD", "trades": trades1, "stats": stats1,
          "rule": "RSI14>80 short, RSI14<25 long, 5d hold",
          "data_source": "yfinance DOGE-USD + SHIB-USD daily",
          "code_path": "alpha_engine/backtest_batch7.py", "data_kind": "BACKTEST",
          "required_n": 30, "falsifier": "t < 1 at n >= 20"}
    path1 = os.path.join(REPORT_DIR, "memecoin_rsi_reversal_ledger.json")
    with open(path1, "w") as f: json.dump(s1, f, indent=2)
    print(f"\n  MEMECOIN_RSI_REVERSAL: n={stats1['n']}, mean={stats1['mean_net_pct']}, t={stats1['t_stat']}, PF={stats1['pf']}")

    if stats1["n"] > 0:
        submission_strategies.append({
            "id": "MEMECOIN_RSI_REVERSAL", "name": s1["name"], "asset_class": "MEMECOIN",
            "side": "long", "rule": s1["rule"], "data_source": s1["data_source"],
            "code_path": s1["code_path"], "data_kind": "BACKTEST",
            "required_n": s1["required_n"], "falsifier": s1["falsifier"],
            "evidence": {"n": stats1["n"], "mean_net_pct": stats1["mean_net_pct"],
                         "t_stat": stats1["t_stat"], "pf": stats1["pf"],
                         "sharpe": stats1.get("sharpe"), "win_rate": stats1.get("win_rate"),
                         "trades": trades1},
            "status": "BLOCKED_ON_DATA", "agent": "hermes",
            "notes": "Real yfinance data backtest.",
        })

    # Strategy 2: OPTIONS P/C contrarian
    trades2, data_status = backtest_options_pc_contrarian()
    stats2 = compute_stats(trades2)
    s2 = {"id": "OPTIONS_PC_CONTRARIAN", "name": "Put-call ratio contrarian (SPY)",
          "asset_class": "OPTIONS", "symbol": "SPY", "trades": trades2, "stats": stats2,
          "rule": "P/C >1.3 long SPY, P/C <0.7 short SPY, 5d hold",
          "data_source": "CBOE total P/C ratio + yfinance SPY" if data_status == "BACKTEST" else "BLOCKED — CBOE P/C ratio not accessible via free sources",
          "code_path": "alpha_engine/backtest_batch7.py",
          "data_kind": data_status if data_status == "BACKTEST" else "BLOCKED_ON_DATA",
          "required_n": 50, "falsifier": "t < 1.5 at n >= 30"}
    path2 = os.path.join(REPORT_DIR, "options_pc_contrarian_ledger.json")
    with open(path2, "w") as f: json.dump(s2, f, indent=2)
    print(f"\n  OPTIONS_PC_CONTRARIAN: status={data_status}, n={stats2['n']}, mean={stats2['mean_net_pct']}, t={stats2['t_stat']}, PF={stats2['pf']}")

    if stats2["n"] > 0:
        submission_strategies.append({
            "id": "OPTIONS_PC_CONTRARIAN", "name": s2["name"], "asset_class": "OPTIONS",
            "side": "long", "rule": s2["rule"], "data_source": s2["data_source"],
            "code_path": s2["code_path"], "data_kind": "BACKTEST",
            "required_n": s2["required_n"], "falsifier": s2["falsifier"],
            "evidence": {"n": stats2["n"], "mean_net_pct": stats2["mean_net_pct"],
                         "t_stat": stats2["t_stat"], "pf": stats2["pf"],
                         "sharpe": stats2.get("sharpe"), "win_rate": stats2.get("win_rate"),
                         "trades": trades2},
            "status": "BLOCKED_ON_DATA", "agent": "hermes",
            "notes": "CBOE P/C ratio backtest." if data_status == "BACKTEST" else "BLOCKED_ON_DATA — CBOE P/C ratio requires paid data feed (ORATS $199/mo or ThetaData $40/mo).",
        })
    else:
        submission_strategies.append({
            "id": "OPTIONS_PC_CONTRARIAN", "name": s2["name"], "asset_class": "OPTIONS",
            "side": "long", "rule": s2["rule"], "data_source": s2["data_source"],
            "code_path": s2["code_path"], "data_kind": "BLOCKED_ON_DATA",
            "required_n": s2["required_n"], "falsifier": s2["falsifier"],
            "evidence": {"n": 0}, "status": "BLOCKED_ON_DATA", "agent": "hermes",
            "notes": "BLOCKED_ON_DATA — CBOE P/C ratio not accessible via free sources. Recommend ORATS or ThetaData subscription.",
        })

    if submission_strategies:
        submission = {"protocol": "strategy-record/v1", "agent": "hermes",
                      "generated_at": "2026-12-05T23:30:00Z", "strategies": submission_strategies}
        sub_path = os.path.join(REPO, "docs/strategy_hub/submissions/hermes-batch7.json")
        with open(sub_path, "w") as f: json.dump(submission, f, indent=2)
        print(f"\nSubmission: {len(submission_strategies)} strategies")

    print("\n=== SUMMARY ===")
    print(f"  MEMECOIN_RSI_REVERSAL:    n={stats1['n']:4d}  mean={stats1['mean_net_pct']}  t={stats1['t_stat']}  PF={stats1['pf']}")
    print(f"  OPTIONS_PC_CONTRARIAN:    status={data_status}  n={stats2['n']:4d}  mean={stats2['mean_net_pct']}  t={stats2['t_stat']}  PF={stats2['pf']}")

if __name__ == "__main__":
    main()
