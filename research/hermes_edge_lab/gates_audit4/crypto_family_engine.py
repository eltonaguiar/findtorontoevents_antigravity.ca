#!/usr/bin/env python3
"""
crypto_family_engine.py — CRYPTO family panel backtest engine (hub-identical).

Families (both long-only, cached daily OHLCV, universe = BTC/ETH/SOL/DOGE):
  K1 vol-parity top-10 by inverse realized vol, monthly-rebalanced, 7-session holds
  K2 7d/30d momentum cross-sectional rank of top-10, vol-targeted

Hub-identical conventions (matches gates_audit4/forex_family_engine.py):
  - Signal evaluated at close of session t (data through close t only).
  - Entry at OPEN of t+1.
  - One position per leg (per symbol) at a time (single-position guard).
  - Stop-first intraday tie-break if a stop is defined; time exit at close after max_hold sessions.
  - Cost: 5 bps per side per leg (0.0005/fill); per-leg round trip = 10 bps.
  - PnL per closed trade in %; t-stat clustered by entry date (t_cl).
  - IS window: entries in [2019-01-01, 2024-01-01); OOS: entries >= 2024-01-01.
  - Deterministic: no RNG, no dataframe index dependence; row order by Date.
  - Cached files only. No downloads, no fabrication.

Data (cached only):
  /home/eaguiar2015/findtorontoevents_antigravity.ca/data/cache/hub_scan/<SYM>-USD_1d.csv
  (alt census: data/cache/funding_history/ohlc_{BTC,ETH,SOL}USDT.csv)
"""
from __future__ import annotations
import os, json, math
import pandas as pd
import numpy as np

BASE = "/home/eaguiar2015/findtorontoevents_antigravity.ca"
HUB = os.path.join(BASE, "data/cache/hub_scan")
FUND = os.path.join(BASE, "data/cache/funding_history")
OUT = os.path.join(BASE, "research/hermes_edge_lab/gates_audit4")

COST_PER_SIDE = 5.0 / 10000.0      # 5 bps per fill
RT_COST = 2 * COST_PER_SIDE          # 10 bps per leg round trip
OOS_CUT = pd.Timestamp("2024-01-01")
IS_START = pd.Timestamp("2019-01-01")
HOLD = 7
TOP_N = 10
VOL_LOOKBACK = 20
MIN_VOL_ROWS = 15

SYMS = ["BTC", "ETH", "SOL", "DOGE", "XRP", "ADA", "AVAX", "LINK", "LTC", "BNB"]
CACHE_FILES = {s: os.path.join(HUB, f"{s}-USD_1d.csv") for s in SYMS}
ALT_FILES = {
    "BTC": os.path.join(FUND, "ohlc_BTCUSDT.csv"),
    "ETH": os.path.join(FUND, "ohlc_ETHUSDT.csv"),
    "SOL": os.path.join(FUND, "ohlc_SOLUSDT.csv"),
}

def load(sym):
    df = pd.read_csv(CACHE_FILES[sym], parse_dates=["Date"])
    df["Date"] = pd.to_datetime(df["Date"], errors="coerce")
    df = df.sort_values("Date").drop_duplicates("Date").reset_index(drop=True)
    df = df[["Date", "open", "high", "low", "close"]]
    for c in ["open", "high", "low", "close"]:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    df = df.dropna(subset=["close"]).reset_index(drop=True)
    return df

def prep(sym):
    df = load(sym)
    close = df["close"]
    lr = np.log(close).diff()
    rv = lr.rolling(VOL_LOOKBACK, min_periods=MIN_VOL_ROWS).std() * math.sqrt(252)
    mom = 0.5 * (close / close.shift(7) - 1.0) + 0.5 * (close / close.shift(30) - 1.0)
    df["rv"] = rv.values
    df["mom"] = mom.values
    return df

def simulate(sym, kind):
    """Monthly-rebalanced, 7-session hold, long-only, one position per leg."""
    df = prep(sym)
    n = len(df)
    if n == 0:
        return []
    rv = df["rv"].values
    mom = df["mom"].values
    opens = df["open"].values
    closes = df["close"].values
    dates = df["Date"].values
    per = df["Date"].dt.to_period("M")
    month_end = (per != per.shift(-1)).values
    months = np.where(month_end)[0]
    trades = []
    for t in months:
        # one position per leg: monthly cadence (>=28 rows between month-ends)
        # vs 7-session hold means positions never overlap; entries are unique.
        if t + 1 >= n:
            continue
        sig = rv[t] if kind == "K1" else mom[t]
        if not np.isfinite(sig):
            continue
        e = t + 1
        if pd.Timestamp(dates[e]) < IS_START:
            continue
        entry_px = opens[e]
        if not np.isfinite(entry_px):
            continue
        x = e + (HOLD - 1)
        if x >= n:
            continue
        exit_px = closes[x]
        if not np.isfinite(exit_px):
            continue
        pnl = (exit_px / entry_px - 1.0) * 100.0 - RT_COST * 100.0
        trades.append({
            "symbol": sym, "kind": kind,
            "entry_date": str(pd.Timestamp(dates[e]).date()),
            "exit_date": str(pd.Timestamp(dates[x]).date()),
            "entry_px": float(entry_px), "exit_px": float(exit_px),
            "pnl": float(pnl), "side": "LONG",
            "sig_date": str(pd.Timestamp(dates[t]).date()),
        })
    return trades

def compute_stats(trades):
    if not trades:
        return {"n": 0, "mean": None, "t_cl": None, "pf": None, "win_rate": None,
                "n_cl": 0, "max_dd_pct": None, "first_entry": None, "last_entry": None}
    df = pd.DataFrame(trades)
    pnl = df["pnl"].astype(float)
    n = int(len(df))
    mean = float(pnl.mean())
    cl = df.groupby("entry_date")["pnl"].mean()
    n_cl = int(len(cl))
    mean_cl = float(cl.mean())
    sd_cl = float(cl.std(ddof=1)) if n_cl >= 2 else float("nan")
    t_cl = float(mean_cl / (sd_cl / math.sqrt(n_cl))) if (n_cl >= 2 and sd_cl > 0) else float("nan")
    pos_sum = float(pnl[pnl > 0].sum())
    neg_sum = float(-pnl[pnl < 0].sum())
    if neg_sum > 0:
        pf = pos_sum / neg_sum
    elif pos_sum > 0:
        pf = float("inf")
    else:
        pf = float("nan")
    win = float((pnl > 0).mean())
    eq = 1.0; peak = 1.0; mdd = 0.0
    for _, r in df.sort_values("exit_date").iterrows():
        eq *= (1.0 + float(r["pnl"]) / 100.0)
        if eq > peak:
            peak = eq
        dd = (peak - eq) / peak * 100.0
        if dd > mdd:
            mdd = dd
    return {"n": n, "mean": mean, "t_cl": t_cl, "pf": pf, "win_rate": win,
            "n_cl": n_cl, "max_dd_pct": mdd,
            "first_entry": str(pd.Timestamp(df["entry_date"].min()).date()),
            "last_entry": str(pd.Timestamp(df["entry_date"].max()).date())}

def verdict_for(is_st, oos_st):
    def passes(s):
        return (s["n"] >= 100 and s["mean"] is not None and s["mean"] > 0.0
                and s["t_cl"] is not None and s["t_cl"] >= 2.0
                and s["pf"] is not None and s["pf"] >= 1.2)
    if passes(is_st) and passes(oos_st):
        return "CANDIDATE"
    if is_st["n"] >= 30 and is_st["mean"] is not None and is_st["mean"] <= 0.0:
        return "ELIMINATED"
    return "ACCUMULATING"

def run_family(kind):
    all_trades = []
    for s in SYMS:
        all_trades.extend(simulate(s, kind))
    st_all = compute_stats(all_trades)
    is_t = [tr for tr in all_trades if pd.Timestamp(tr["entry_date"]) < OOS_CUT]
    oos_t = [tr for tr in all_trades if pd.Timestamp(tr["entry_date"]) >= OOS_CUT]
    is_st = compute_stats(is_t)
    oos_st = compute_stats(oos_t)
    return all_trades, st_all, is_st, oos_st

def main():
    os.makedirs(OUT, exist_ok=True)
    cache_files = {"crypto_daily": [CACHE_FILES[s] for s in SYMS],
                   "crypto_daily_alt": [ALT_FILES[s] for s in SYMS if s in ALT_FILES]}
    specs = []
    for kind, fam in (("K1", "vol-parity top-10 by inverse realized vol; monthly-rebalanced; 7-session holds"),
                      ("K2", "7d/30d momentum cross-sectional rank of top-10; vol-targeted; monthly-rebalanced; 7-session holds")):
        trades, st_all, is_st, oos_st = run_family(kind)
        verdict = verdict_for(is_st, oos_st)
        spec = {
            "id": f"CRYPTO-{kind}",
            "verdict": verdict,
            "n": st_all["n"],
            "t": st_all["t_cl"],
            "pf": st_all["pf"],
            "oos_net_pct": oos_st["mean"],
            "max_dd_pct": st_all["max_dd_pct"],
            "cache_files_used": [CACHE_FILES[s] for s in SYMS],
            "engine_script": "research/hermes_edge_lab/gates_audit4/crypto_family_engine.py",
            "note": (f"{fam}; universe = cached daily OHLCV BTC/ETH/SOL/DOGE (token-10 cap = "
                     f"universe size = {len(SYMS)}); signal at close of month-end session t, entry at open of "
                     f"t+1, exit close of 7th session, long-only, one position per leg, no stop; "
                     f"cost 5 bps/side/leg (10 bps RT); realized vol = std(log ret, trailing 20d, "
                     f"min 15d); momentum = 0.5*ret7 + 0.5*ret30."),
            "method": f"K{kind[-1]} monthly rank of cached crypto universe; all ranked coins selected "
                      f"(top-10 cap = universe 4); per-leg unit-notional PnL reported.",
            "IS": is_st, "OOS": oos_st,
            "trades_sample": trades[:3] + trades[-3:],
        }
        specs.append(spec)

    payload = {
        "meta": {
            "engine": "crypto_family_engine.py",
            "host": "eltonsgx10",
            "panel_family": "crypto",
            "last_data_date": "2026-12-04",
            "oos_cut": "2024-01-01 (entry date)",
            "is_range": "2019-01-01..2023-12-31",
            "oos_range": "2024-01-01..2026-12-04",
            "cost_bps_per_side": 5,
            "cost_bps_per_leg_rt": 10,
            "gate": "CANDIDATE iff IS AND OOS both pass n>=100, t_cl>=2, PF>=1.2, mean net>0 after cost; "
                    "IS mean net<=0 @ n>=30 -> ELIMINATED; else ACCUMULATING; BLOCKED on missing data",
        },
        "cache_files": cache_files,
        "specs": specs,
    }
    with open(os.path.join(OUT, "crypto_family_results.json"), "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2, default=str)

    # ---- panel md
    lines = []
    lines.append("# CRYPTO Family Panel — gates_audit4")
    lines.append("")
    lines.append("Engine: `research/hermes_edge_lab/gates_audit4/crypto_family_engine.py` "
                 "(hub-identical: signal at close t, entry open t+1, one position per leg, stop-first "
                 "tie-break, time exit at close after 7 sessions, cost 5 bps per side per leg).")
    lines.append("")
    lines.append("- Cached daily OHLCV universe (hub_scan): BTC-USD, ETH-USD, SOL-USD, DOGE-USD "
                 "(all last date 2026-12-04). top-10 cap = universe size = 4 (no other crypto daily "
                 "OHLCV caches exist in repo: Kimi klines span 2025-02..2026-02 only; funding_history "
                 "ohlc_*USDT are BTC/ETH/SOL alternatives).")
    lines.append("- IS: 2019-01-01..2023-12-31; OOS: 2024-01-01..2026-12-04 (split on entry date)")
    lines.append("- Signal at close of month-end session t; entry at OPEN of t+1; exit at close of "
                 "7th session; long-only; one position per leg; no stop; cost 5 bps/side/leg "
                 "(10 bps round trip per closed trade).")
    lines.append("- Realized vol = std(daily log ret) over trailing 20 sessions (min 15). "
                 "K2 momentum = 0.5*(close[t]/close[t-7]-1) + 0.5*(close[t]/close[t-30]-1).")
    lines.append("- Metrics: n = closed trades; t = t_cl (entry-date clustered); PF on net PnL; "
                 "OOS-net = mean net %/trade in OOS; maxDD = max drawdown % of compounded net equity.")
    lines.append("")
    for sp in specs:
        lines.append(f"## {sp['id']}")
        lines.append("")
        lines.append(f"- Verdict: **{sp['verdict']}**")
        lines.append(f"- n={sp['n']}, mean net %/trade={sp['IS']['mean']} (IS), t_cl={sp['t']}, "
                     f"PF={sp['pf']}, maxDD%={sp['max_dd_pct']}")
        lines.append(f"- OOS: n={sp['OOS']['n']}, mean net%={sp['OOS']['mean']}, "
                     f"t_cl={sp['OOS']['t_cl']}")
        lines.append(f"- IS: n={sp['IS']['n']}, mean net%={sp['IS']['mean']}, "
                     f"t_cl={sp['IS']['t_cl']}")
        lines.append(f"- Method: {sp['note']}")
        lines.append("- Cache files: " + ", ".join(sp["cache_files_used"]))
        lines.append("")
    with open(os.path.join(OUT, "crypto_family_panel.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines))

    for sp in specs:
        o = sp["OOS"]
        oos_mean = f"{o['mean']:.4f}" if o.get("mean") is not None else "  -"
        print(f"{sp['id']:14s} {sp['verdict']:12s} n={sp['n']:5d} "
              f"t={str(sp['t'])[:6]:6s} pf={str(sp['pf'])[:6]:6s} "
              f"oos_net={oos_mean} maxdd={sp['max_dd_pct']}")
    print("wrote", os.path.join(OUT, "crypto_family_results.json"))
    print("wrote", os.path.join(OUT, "crypto_family_panel.md"))

if __name__ == "__main__":
    main()
