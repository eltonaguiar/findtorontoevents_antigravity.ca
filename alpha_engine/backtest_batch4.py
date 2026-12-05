#!/usr/bin/env python3
"""
FUTURES overnight gap reversal + PENNY volume-weighted dip-buy.
Direct execution to avoid subagent rate limits.
"""
import json, os, sys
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

def make_trade(symbol, side, entry_date, entry_px, exit_date, exit_px, cost_bps):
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

# === Strategy 1: FUTURES overnight gap reversal (ES=F) ===
def backtest_futures_gap_reversal():
    print("=== FUTURES overnight gap reversal ===")
    print("Downloading ES=F...")
    df = yf.download("ES=F", start="2020-01-01", end="2026-12-05", progress=False)
    if df.empty: return []
    close = df["Close"].squeeze()
    opn = df["Open"].squeeze()
    prev_close = close.shift(1)
    gap_pct = (opn - prev_close) / prev_close

    trades = []
    cost = 2.0  # 2 bps per side for futures
    for i in range(1, len(df)):
        if pd.notna(gap_pct.iloc[i]):
            if gap_pct.iloc[i] > 0.005:  # gap up >0.5%, short
                trades.append(make_trade("ES=F", "short", df.index[i], opn.iloc[i],
                                         df.index[i], close.iloc[i], cost))
            elif gap_pct.iloc[i] < -0.005:  # gap down >0.5%, long
                trades.append(make_trade("ES=F", "long", df.index[i], opn.iloc[i],
                                         df.index[i], close.iloc[i], cost))
    return trades

# === Strategy 2: PENNY volume-weighted dip-buy ===
def backtest_penny_dip_buy():
    print("\n=== PENNY volume-weighted dip-buy ===")
    universe_path = os.path.join(REPO, "data/penny_universe_expanded.json")
    if not os.path.exists(universe_path):
        print(f"Universe file not found: {universe_path}")
        # Fallback to a smaller universe
        symbols = ["SNDL", "CEI", "PROG", "ZOM", "SOFI", "GME", "AMC", "BBIG", "INYA", "MULN"]
    else:
        with open(universe_path) as f:
            uni = json.load(f)
        symbols = uni if isinstance(uni, list) else uni.get("symbols", uni.get("universe", []))

    print(f"Universe: {len(symbols)} symbols")
    cost = 30.0  # 30 bps per side for penny stocks

    all_trades = []
    for sym in symbols[:30]:  # Sample 30 to keep it manageable
        try:
            df = yf.download(sym, start="2020-01-01", end="2026-12-05", progress=False, timeout=10)
            if df.empty or len(df) < 50: continue
            close = df["Close"].squeeze()
            vol = df["Volume"].squeeze()
            vol_avg = vol.rolling(20).mean()
            rsi_val = rsi(close, 14)

            hold = 3
            i = 20
            while i < len(df) - hold:
                if (pd.notna(vol.iloc[i]) and pd.notna(vol_avg.iloc[i]) and
                    vol_avg.iloc[i] > 0 and vol.iloc[i] > 5 * vol_avg.iloc[i] and
                    pd.notna(rsi_val.iloc[i]) and rsi_val.iloc[i] < 30):

                    entry_px = close.iloc[i]
                    exit_idx = min(i + hold, len(df) - 1)
                    exit_px = close.iloc[exit_idx]

                    # Check stop loss: -7%
                    for j in range(i+1, exit_idx+1):
                        if (close.iloc[j] - entry_px) / entry_px < -0.07:
                            exit_idx = j
                            exit_px = close.iloc[j]
                            break

                    trades_for_this = make_trade(sym, "long", df.index[i], entry_px,
                                                df.index[exit_idx], exit_px, cost)
                    all_trades.append(trades_for_this)
                    i = exit_idx + 1
                else:
                    i += 1
        except Exception as e:
            print(f"  {sym}: {e}")
            continue

    print(f"Total trades across {min(30, len(symbols))} symbols: {len(all_trades)}")
    return all_trades

def main():
    os.makedirs(REPORT_DIR, exist_ok=True)

    # Strategy 1
    trades1 = backtest_futures_gap_reversal()
    stats1 = compute_stats(trades1)
    s1 = {"id": "FU_GAP_REVERSAL", "name": "Futures overnight gap reversal (ES=F)",
          "asset_class": "FUTURES", "symbol": "ES=F", "trades": trades1, "stats": stats1,
          "rule": "Gap >0.5% short at open, gap <-0.5% long at open, exit at close (1d hold)",
          "data_source": "yfinance ES=F daily OHLCV", "code_path": "alpha_engine/backtest_batch4.py",
          "data_kind": "BACKTEST", "required_n": 100, "falsifier": "t < 1.5 at n >= 50"}
    path1 = os.path.join(REPORT_DIR, "fu_gap_reversal_ledger.json")
    with open(path1, "w") as f: json.dump(s1, f, indent=2)
    print(f"  n={stats1['n']}, mean={stats1['mean_net_pct']}, t={stats1['t_stat']}, PF={stats1['pf']}")

    # Strategy 2
    trades2 = backtest_penny_dip_buy()
    stats2 = compute_stats(trades2)
    s2 = {"id": "PC_VOL_DIP_BUY", "name": "Penny volume-weighted dip-buy",
          "asset_class": "PENNY", "symbol": "PENNY_UNIVERSE", "trades": trades2, "stats": stats2,
          "rule": "Volume >5x avg AND RSI<30, long at close, 3d hold, -7% stop",
          "data_source": "yfinance penny universe daily OHLCV", "code_path": "alpha_engine/backtest_batch4.py",
          "data_kind": "BACKTEST", "required_n": 50, "falsifier": "t < 1 at n >= 30"}
    path2 = os.path.join(REPORT_DIR, "pc_vol_dip_buy_ledger.json")
    with open(path2, "w") as f: json.dump(s2, f, indent=2)
    print(f"  n={stats2['n']}, mean={stats2['mean_net_pct']}, t={stats2['t_stat']}, PF={stats2['pf']}")

    # Build submission
    submission_strategies = []
    for s, sid, side in [(s1, "FU_GAP_REVERSAL", "short"), (s2, "PC_VOL_DIP_BUY", "long")]:
        if s["stats"]["n"] > 0:
            submission_strategies.append({
                "id": sid, "name": s["name"], "asset_class": s["asset_class"],
                "side": side, "rule": s["rule"], "data_source": s["data_source"],
                "code_path": s["code_path"], "data_kind": "BACKTEST",
                "required_n": s["required_n"], "falsifier": s["falsifier"],
                "evidence": {"n": s["stats"]["n"], "mean_net_pct": s["stats"]["mean_net_pct"],
                             "t_stat": s["stats"]["t_stat"], "pf": s["stats"]["pf"],
                             "sharpe": s["stats"].get("sharpe"), "win_rate": s["stats"].get("win_rate"),
                             "trades": s["trades"]},
                "status": "BLOCKED_ON_DATA", "agent": "hermes",
                "notes": "Real yfinance data backtest. Direct execution.",
            })

    if submission_strategies:
        submission = {"protocol": "strategy-record/v1", "agent": "hermes",
                      "generated_at": "2026-12-05T22:00:00Z", "strategies": submission_strategies}
        sub_path = os.path.join(REPO, "docs/strategy_hub/submissions/hermes-batch4.json")
        with open(sub_path, "w") as f: json.dump(submission, f, indent=2)
        print(f"\nSubmission: {len(submission_strategies)} strategies")

    print("\n=== SUMMARY ===")
    print(f"  FU_GAP_REVERSAL: n={stats1['n']}, mean={stats1['mean_net_pct']}, t={stats1['t_stat']}, PF={stats1['pf']}")
    print(f"  PC_VOL_DIP_BUY:  n={stats2['n']}, mean={stats2['mean_net_pct']}, t={stats2['t_stat']}, PF={stats2['pf']}")

if __name__ == "__main__":
    main()
