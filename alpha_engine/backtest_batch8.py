#!/usr/bin/env python3
"""
Batch 8: Complete remaining P10 strategies directly.
1. ETF_SECTOR_ROT_63: Top-3 sector ETF momentum, 63d lookback, monthly rebalance
2. BOND_CURVE_STEEPENER: TLT/IEF ratio z-score mean reversion (proxy for 2s10s)
3. EQUITY_EARNINGS_GAP_FADE: Large gap (>5%) fade on QQQ, 5d hold
4. CRYPTO_FUNDING_CARRY: Try Binance funding API, fallback to BTC basis proxy
"""
import json, os, sys
import numpy as np
import pandas as pd
import yfinance as yf

REPO = "/home/eaguiar2015/findtorontoevents_antigravity.ca"
REPORT_DIR = os.path.join(REPO, "reports")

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

def backtest_etf_sector_rot_63():
    """Top-3 sector ETF momentum, 63d lookback, monthly rebalance."""
    print("=== ETF_SECTOR_ROT_63 ===")
    sectors = ["XLK", "XLF", "XLE", "XLV", "XLI", "XLP", "XLY", "XLRE", "XLB", "XLU", "XLV"]
    sectors = list(set(sectors))
    data = yf.download(sectors, start="2015-01-01", end="2026-12-05", progress=False)
    if data.empty: return []

    close = data["Close"]
    if isinstance(close, pd.Series): close = close.to_frame()

    # Calculate 63d returns
    returns_63d = close.pct_change(63)

    # Monthly rebalance: first trading day of each month
    monthly_dates = close.resample("MS").first().index
    trades = []
    cost = 2.0  # 2 bps per side for ETFs

    for i in range(1, len(monthly_dates)):
        date = monthly_dates[i]
        if date not in close.index:
            date = close.index[close.index.get_indexer([date], method="nearest")[0]]

        # Get 63d returns for all sectors
        rets = returns_63d.loc[date].dropna()
        if len(rets) < 3: continue

        # Pick top 3
        top3 = rets.nlargest(3).index.tolist()

        # Hold for 1 month (until next rebalance)
        next_date = monthly_dates[i] if i + 1 < len(monthly_dates) else close.index[-1]
        if i + 1 < len(monthly_dates):
            next_date = monthly_dates[i + 1]
            if next_date not in close.index:
                next_date = close.index[close.index.get_indexer([next_date], method="nearest")[0]]

        for sym in top3:
            entry_px = close.loc[date, sym]
            exit_px = close.loc[next_date, sym]
            if pd.notna(entry_px) and pd.notna(exit_px) and entry_px > 0:
                trades.append(make_trade(sym, "long", date, entry_px, next_date, exit_px, cost))

    return trades

def backtest_bond_curve_steepener():
    """TLT/IEF ratio z-score mean reversion. High ratio (steep curve) → expect flattening → short TLT."""
    print("\n=== BOND_CURVE_STEEPENER ===")
    print("Downloading TLT and IEF...")
    tlt = yf.download("TLT", start="2015-01-01", end="2026-12-05", progress=False)
    ief = yf.download("IEF", start="2015-01-01", end="2026-12-05", progress=False)
    if tlt.empty or ief.empty: return []

    tlt_c = tlt["Close"].squeeze()
    ief_c = ief["Close"].squeeze()
    common = tlt_c.index.intersection(ief_c.index)
    tlt_c = tlt_c.loc[common]
    ief_c = ief_c.loc[common]
    ratio = tlt_c / ief_c

    lookback = 60
    ratio_mean = ratio.rolling(lookback).mean()
    ratio_std = ratio.rolling(lookback).std()
    z = (ratio - ratio_mean) / ratio_std.replace(0, np.nan)

    trades = []
    cost = 2.0
    hold = 30
    i = lookback
    while i < len(ratio) - hold:
        if pd.notna(z.iloc[i]):
            if z.iloc[i] > 1.5:
                # Curve too steep → short TLT (expect flattening)
                exit_idx = min(i + hold, len(tlt_c) - 1)
                trades.append(make_trade("TLT", "short", tlt_c.index[i], tlt_c.iloc[i],
                                        tlt_c.index[exit_idx], tlt_c.iloc[exit_idx], cost))
                i = exit_idx + 1
                continue
            elif z.iloc[i] < -1.5:
                # Curve too flat → long TLT (expect steepening)
                exit_idx = min(i + hold, len(tlt_c) - 1)
                trades.append(make_trade("TLT", "long", tlt_c.index[i], tlt_c.iloc[i],
                                        tlt_c.index[exit_idx], tlt_c.iloc[exit_idx], cost))
                i = exit_idx + 1
                continue
        i += 1
    return trades

def backtest_equity_earnings_gap_fade():
    """Large gap (>5%) fade on QQQ, 5d hold. Proxy for earnings-gap fade."""
    print("\n=== EQUITY_EARNINGS_GAP_FADE ===")
    print("Downloading QQQ...")
    df = yf.download("QQQ", start="2015-01-01", end="2026-12-05", progress=False)
    if df.empty: return []
    close = df["Close"].squeeze()
    opn = df["Open"].squeeze()
    prev_close = close.shift(1)
    gap_pct = (opn - prev_close) / prev_close

    trades = []
    cost = 2.0
    hold = 5
    for i in range(1, len(df) - hold):
        if pd.notna(gap_pct.iloc[i]):
            if gap_pct.iloc[i] > 0.05:  # gap up >5%, short
                exit_idx = min(i + hold, len(df) - 1)
                trades.append(make_trade("QQQ", "short", df.index[i], opn.iloc[i],
                                        df.index[exit_idx], close.iloc[exit_idx], cost))
            elif gap_pct.iloc[i] < -0.05:  # gap down >5%, long
                exit_idx = min(i + hold, len(df) - 1)
                trades.append(make_trade("QQQ", "long", df.index[i], opn.iloc[i],
                                        df.index[exit_idx], close.iloc[exit_idx], cost))
    return trades

def backtest_crypto_funding_carry():
    """Try Binance funding rate API. If unavailable, use BTC futures-spot basis."""
    print("\n=== CRYPTO_FUNDING_CARRY ===")
    # Try Binance public API for funding rate history
    try:
        import urllib.request
        url = "https://fapi.binance.com/fapi/v1/fundingRate?symbol=BTCUSDT&limit=1000"
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read())
        print(f"  Got {len(data)} funding rate records from Binance")

        # Convert to DataFrame
        fr_data = pd.DataFrame(data)
        fr_data["fundingTime"] = pd.to_datetime(fr_data["fundingTime"], unit="ms")
        fr_data = fr_data.set_index("fundingTime")
        fr_data["fundingRate"] = fr_data["fundingRate"].astype(float)

        # Download BTC spot price
        btc = yf.download("BTC-USD", start="2020-01-01", end="2026-12-05", progress=False)
        btc_close = btc["Close"].squeeze()

        trades = []
        cost = 5.0
        hold = 3  # 3 days hold (funding is 8hr, but we hold 3 days)

        # Align funding rate with BTC price
        for i in range(len(fr_data)):
            fr_time = fr_data.index[i]
            fr_rate = fr_data.iloc[i]["fundingRate"]

            # Find nearest BTC price
            nearest_idx = btc_close.index.get_indexer([fr_time], method="nearest")[0]
            if nearest_idx < 0 or nearest_idx + hold >= len(btc_close): continue

            entry_px = btc_close.iloc[nearest_idx]
            exit_idx = min(nearest_idx + hold, len(btc_close) - 1)
            exit_px = btc_close.iloc[exit_idx]

            if fr_rate > 0.0003:  # Funding > 0.03% → longs paying → short
                trades.append(make_trade("BTC-USD", "short", btc_close.index[nearest_idx], entry_px,
                                        btc_close.index[exit_idx], exit_px, cost))
            elif fr_rate < -0.0003:  # Funding < -0.03% → shorts paying → long
                trades.append(make_trade("BTC-USD", "long", btc_close.index[nearest_idx], entry_px,
                                        btc_close.index[exit_idx], exit_px, cost))

        return trades
    except Exception as e:
        print(f"  Binance API failed: {e}")
        print("  Using BTC futures-spot basis as proxy...")
        # Download BTC and BTC-USD futures (if available via yfinance)
        btc_spot = yf.download("BTC-USD", start="2020-01-01", end="2026-12-05", progress=False)
        # No BTC futures on yfinance, so we can't compute basis
        print("  No futures data available via yfinance for basis calculation.")
        return []

def main():
    os.makedirs(REPORT_DIR, exist_ok=True)
    submission_strategies = []

    strategies = [
        ("ETF_SECTOR_ROT_63", backtest_etf_sector_rot_63, "ETF", "long",
         "Top-3 sector ETF momentum, 63d lookback, monthly rebalance",
         "yfinance sector ETFs daily", 50, "t < 1.5 at n >= 30"),
        ("BOND_CURVE_STEEPENER", backtest_bond_curve_steepener, "BOND", "long",
         "TLT/IEF ratio z-score mean reversion, z>1.5 short TLT, z<-1.5 long TLT, 30d hold",
         "yfinance TLT + IEF daily", 30, "t < 1 at n >= 20"),
        ("EQUITY_EARNINGS_GAP_FADE", backtest_equity_earnings_gap_fade, "EQUITY", "long",
         "Fade QQQ gaps >5% (earnings-gap proxy), 5d hold",
         "yfinance QQQ daily OHLCV", 30, "t < 1 at n >= 20"),
        ("CRYPTO_FUNDING_CARRY", backtest_crypto_funding_carry, "CRYPTO", "long",
         "Short BTC when funding >0.03%, long when <-0.03%, 3d hold",
         "Binance funding API + yfinance BTC-USD", 30, "t < 1 at n >= 20"),
    ]

    for sid, func, ac, side, rule, ds, rn, fals in strategies:
        print(f"\n=== {sid} ===")
        try:
            trades = func()
            stats = compute_stats(trades)

            ledger = {"id": sid, "name": rule, "asset_class": ac, "trades": trades,
                      "stats": stats, "rule": rule, "data_source": ds,
                      "code_path": "alpha_engine/backtest_batch8.py", "data_kind": "BACKTEST"}
            path = os.path.join(REPORT_DIR, f"{sid.lower()}_ledger.json")
            with open(path, "w") as f: json.dump(ledger, f, indent=2)
            print(f"  n={stats['n']}, mean={stats['mean_net_pct']}, t={stats['t_stat']}, PF={stats['pf']}")

            if stats["n"] > 0:
                submission_strategies.append({
                    "id": sid, "name": rule, "asset_class": ac, "side": side,
                    "rule": rule, "data_source": ds, "code_path": "alpha_engine/backtest_batch8.py",
                    "data_kind": "BACKTEST", "required_n": rn, "falsifier": fals,
                    "evidence": {"n": stats["n"], "mean_net_pct": stats["mean_net_pct"],
                                 "t_stat": stats["t_stat"], "pf": stats["pf"],
                                 "sharpe": stats.get("sharpe"), "win_rate": stats.get("win_rate"),
                                 "trades": trades},
                    "status": "BLOCKED_ON_DATA", "agent": "hermes",
                    "notes": "Real yfinance data backtest.",
                })
        except Exception as e:
            print(f"  ERROR: {e}")
            import traceback; traceback.print_exc()

    if submission_strategies:
        submission = {"protocol": "strategy-record/v1", "agent": "hermes",
                      "generated_at": "2026-12-05T23:45:00Z", "strategies": submission_strategies}
        sub_path = os.path.join(REPO, "docs/strategy_hub/submissions/hermes-batch8.json")
        with open(sub_path, "w") as f: json.dump(submission, f, indent=2)
        print(f"\nSubmission: {len(submission_strategies)} strategies")

    print("\n=== SUMMARY ===")
    for s in submission_strategies:
        ev = s["evidence"]
        print(f"  {s['id']:30s} n={ev['n']:4d}  mean={ev['mean_net_pct']}  t={ev['t_stat']}  PF={ev['pf']}")

if __name__ == "__main__":
    main()
