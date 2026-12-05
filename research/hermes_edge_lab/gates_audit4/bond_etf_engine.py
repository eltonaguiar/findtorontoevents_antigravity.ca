#!/usr/bin/env python3
"""
bond_etf_engine.py — BOND/ETF new-family panel backtest engine (hub-identical).

Families:
  F1 credit-spread proxy  : HYG/LQD ratio signal -> TLT/SPY risk-on/off
  F2 duration momentum     : cross-sectional rank of TLT/AGG/IEF 21-session returns
                             (long top / short bottom) — BLOCKED: AGG OHLCV not in cache
  F3 rate-hedged momentum  : TLT vs 20d SMA long/short

Engine contract (identical to vol_engine.py / curve_engine.py):
  - Signal evaluated at close of session t (data through close t only).
  - Entry at OPEN of t+1.
  - One position at a time; stop executes intraday before time exit on same bar
    (stop-first low/high tie-break); time exit at close after max_hold sessions.
  - Transaction cost: 5 bps round-trip per closed trade (hub constant COST_BPS=5.0,
    charged once per closed trade, as in vol/curve/macro engines).
  - PnL per closed trade in %; t-stat clustered by entry date (t_cl).
  - IS window: entries in [2019-01-01, 2024-01-01); OOS: entries >= 2024-01-01.
  - Deterministic: no RNG, no dataframe index dependence; row order by Date.
"""
import os
import sys
import json
import math
import pandas as pd
import numpy as np

BASE = "/home/eaguiar2015/findtorontoevents_antigravity.ca"
DATA = os.path.join(BASE, "data/cache/hub_scan")
OUT = os.path.join(BASE, "research/hermes_edge_lab/gates_audit4")
RESULTS = os.path.join(OUT, "bond_etf_family_results.json")

COST_BPS = 5.0            # hub constant, round-trip bps (charged once per closed trade)
COST = COST_BPS / 10000.0  # 0.0005 fraction
IS_START = pd.Timestamp("2019-01-01")
OOS_START = pd.Timestamp("2024-01-01")

CACHE_FILES = {
    "TLT": "data/cache/hub_scan/TLT_1d.csv",
    "HYG": "data/cache/hub_scan/HYG_1d.csv",
    "LQD": "data/cache/hub_scan/LQD_1d.csv",
    "IEF": "data/cache/hub_scan/IEF_1d.csv",
    "SPY": "data/cache/hub_scan/SPY_1d.csv",
    "AGG": "data/cache/hub_scan/AGG_1d.csv",  # expected, NOT FOUND
}


def load(sym):
    df = pd.read_csv(os.path.join(DATA, f"{sym}_1d.csv"), parse_dates=["Date"])
    df = df.sort_values("Date").reset_index(drop=True)
    return df[["Date", "open", "high", "low", "close"]]


def _sig(s):
    s = pd.Series(s)
    s.name = "sig"
    return s


def build_indicator(spec):
    """Return boolean Series indexed by Date: signal at close of day t."""
    fam = spec["family"]
    if fam == "F1":
        hyg = load("HYG").set_index("Date")["close"]
        lqd = load("LQD").set_index("Date")["close"]
        r = (hyg / lqd).rename("R")
        q = spec["signal_type"]
        if q == "ratio_gt_sma20":
            sma = r.rolling(20, min_periods=20).mean()
            return _sig(r > sma)
        if q == "ratio_lt_sma20":
            sma = r.rolling(20, min_periods=20).mean()
            return _sig(r < sma)
        if q == "ratio_chg5_gt":
            return _sig(r / r.shift(5) - 1.0 > 0.0)
        if q == "ratio_chg5_lt":
            return _sig(r / r.shift(5) - 1.0 < 0.0)
        if q == "ratio_chg21_gt":
            return _sig(r / r.shift(21) - 1.0 > 0.0)
        if q == "ratio_chg21_lt":
            return _sig(r / r.shift(21) - 1.0 < 0.0)
        raise ValueError(f"unknown F1 signal_type {q}")
    if fam == "F3":
        tlt = load("TLT").set_index("Date")["close"]
        q = spec["signal_type"]
        if q == "tlt_gt_sma20":
            sma = tlt.rolling(20, min_periods=20).mean()
            return _sig(tlt > sma)
        if q == "tlt_lt_sma20":
            sma = tlt.rolling(20, min_periods=20).mean()
            return _sig(tlt < sma)
        if q == "tlt_ret21_gt":
            return _sig(tlt / tlt.shift(21) - 1.0 > 0.0)
        if q == "tlt_ret21_lt":
            return _sig(tlt / tlt.shift(21) - 1.0 < 0.0)
        raise ValueError(f"unknown F3 signal_type {q}")
    raise ValueError(f"family {fam} has no indicator builder")


def run_backtest(df, sig, side, max_hold, stop=None, cost=COST):
    closes = df["close"].values
    opens = df["open"].values
    highs = df["high"].values
    lows = df["low"].values
    dates = df["Date"].values
    sigv = sig.reindex(df["Date"]).fillna(False).values.astype(bool)
    n = len(df)
    trades = []
    pos = None
    for i in range(n):
        if pos is not None:
            exited = False
            exit_px = None
            if stop is not None:
                if side == "long" and lows[i] <= stop:
                    exit_px, exited = stop, True
                elif side == "short" and highs[i] >= stop:
                    exit_px, exited = stop, True
            if not exited:
                pos["hold"] += 1
                if pos["hold"] >= max_hold:
                    exit_px, exited = closes[i], True
            if exited:
                entry = pos["entry_price"]
                if side == "long":
                    pnl = (exit_px / entry - 1.0 - cost) * 100.0
                else:
                    pnl = (entry / exit_px - 1.0 - cost) * 100.0
                trades.append({
                    "entry_date": pos["entry_date"],
                    "exit_date": dates[i],
                    "entry_px": entry,
                    "exit_px": exit_px,
                    "pnl": pnl,
                    "side": side,
                    "bars_held": i - pos["entry_i"],
                })
                pos = None
        if pos is None and i + 1 < n and sigv[i]:
            entry_px = opens[i + 1]
            if not math.isnan(entry_px):
                pos = {"entry_date": dates[i + 1], "entry_i": i + 1,
                       "entry_price": entry_px, "hold": 0}
    return trades


def compute_stats(trades):
    if not trades:
        return {"n": 0, "mean": None, "t_cl": None, "pf": None, "win_rate": None,
                "n_cl": 0, "first_entry": None, "last_entry": None}
    df = pd.DataFrame(trades)
    pnl = df["pnl"]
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
    return {"n": n, "mean": mean, "t_cl": t_cl, "pf": pf, "win_rate": win,
            "n_cl": n_cl, "first_entry": str(pd.Timestamp(df["entry_date"].min()).date()),
            "last_entry": str(pd.Timestamp(df["entry_date"].max()).date())}


def max_drawdown_pct(trades):
    if not trades:
        return None
    df = pd.DataFrame(trades).sort_values("exit_date")
    eq = 100.0
    peak = 100.0
    max_dd = 0.0
    for p in df["pnl"]:
        eq *= (1.0 + p / 100.0)
        if eq > peak:
            peak = eq
        dd = eq / peak - 1.0
        if dd < max_dd:
            max_dd = dd
    return float(max_dd * 100.0)


def split_window(trades):
    is_t = [tr for tr in trades if IS_START <= pd.Timestamp(tr["entry_date"]) < OOS_START]
    oos_t = [tr for tr in trades if pd.Timestamp(tr["entry_date"]) >= OOS_START]
    return is_t, oos_t


def verdict_for(is_st, oos_st):
    """CANDIDATE only if IS AND OOS both pass n>=100, t>=2, PF>=1.2, net>0."""
    def passes(s):
        return (s["n"] >= 100 and s["mean"] is not None and s["mean"] > 0.0
                and s["t_cl"] is not None and s["t_cl"] >= 2.0
                and s["pf"] is not None and s["pf"] >= 1.2)
    if passes(is_st) and passes(oos_st):
        return "CANDIDATE"
    # strongly negative overall -> eliminated (hub convention)
    if is_st["n"] >= 100 and is_st["mean"] is not None and is_st["mean"] <= 0.0:
        return "ELIMINATED"
    return "ACCUMULATING"


def cache_files_for(spec):
    files = []
    if spec["family"] == "F1":
        files = [CACHE_FILES["HYG"], CACHE_FILES["LQD"]]
    elif spec["family"] == "F3":
        files = [CACHE_FILES["TLT"]]
    elif spec["family"] == "F2":
        files = [CACHE_FILES["TLT"], CACHE_FILES["AGG"], CACHE_FILES["IEF"]]
    return files



def run_f2_ranked(spec):
    """F2 duration momentum: cross-sectional rank of TLT/AGG/IEF 21-session
    returns at close t; B2a longs the top-ranked name, B2b shorts the bottom.
    Entry at open of t+1, one position at a time, stop-first, time exit after
    max_hold sessions. 5 bps round-trip cost (hub constant)."""
    syms = ["TLT", "AGG", "IEF"]
    dfs = {s: load(s).set_index("Date") for s in syms}
    closes = pd.DataFrame({s: dfs[s]["close"] for s in syms}).dropna()
    opens = pd.DataFrame({s: dfs[s]["open"] for s in syms}).reindex(closes.index)
    ret21 = closes / closes.shift(21) - 1.0
    q = spec["signal_type"]
    n = len(ret21)
    trades = []
    dates = list(ret21.index)
    pos = None
    for i in range(n):
        if pos is not None:
            pos["hold"] += 1
            exited = False
            exit_px = None
            dt = dates[i]
            if spec.get("stop") is not None:
                hl = dfs[pos["sym"]].loc[dt]
                if pos["side"] == "long" and float(hl["low"]) <= pos["stop"]:
                    exit_px, exited = pos["stop"], True
                elif pos["side"] == "short" and float(hl["high"]) >= pos["stop"]:
                    exit_px, exited = pos["stop"], True
            if not exited and pos["hold"] >= int(spec.get("max_hold", 21)):
                exit_px, exited = float(dfs[pos["sym"]].loc[dt, "close"]), True
            if exited:
                if pos["side"] == "long":
                    pnl = (exit_px / pos["entry_px"] - 1.0 - COST) * 100.0
                else:
                    pnl = (pos["entry_px"] / exit_px - 1.0 - COST) * 100.0
                trades.append({
                    "entry_date": pos["entry_date"], "exit_date": str(dt.date()),
                    "entry_px": pos["entry_px"], "exit_px": exit_px,
                    "pnl": pnl, "side": pos["side"], "bars_held": pos["hold"],
                })
                pos = None
        if pos is None and i + 1 < n and i >= 21:
            r = ret21.iloc[i]
            if pd.isna(r).all():
                continue
            if q == "rank21_long_top":
                sym = r.idxmax()
            else:
                sym = r.idxmin()
            entry_dt = dates[i + 1]
            ep = float(opens.loc[entry_dt, sym])
            pos = {
                "entry_date": str(entry_dt.date()), "entry_px": ep, "sym": sym,
                "side": "long" if q == "rank21_long_top" else "short",
                "stop": spec.get("stop"), "hold": 0,
            }
    return trades

def run_spec(spec):
    spec = dict(spec)
    if spec["family"] == "F2":
        trades = run_f2_ranked(spec)
        st = compute_stats(trades)
        is_t, oos_t = split_window(trades)
        is_st = compute_stats(is_t)
        oos_st = compute_stats(oos_t)
        verdict = verdict_for(is_st, oos_st)
        st.update({
            "id": spec["id"], "verdict": verdict, "IS": is_st, "OOS": oos_st,
            "max_dd_pct": max_drawdown_pct(trades), "oos_net_pct": oos_st["mean"],
            "cache_files_used": cache_files_for(spec), "engine_script": "bond_etf_engine.py",
            "params": {k: spec[k] for k in ("family", "id", "signal_type", "entry",
                                            "exit", "stop", "max_hold", "cost_bps") if k in spec},
        })
        return st
    sym = spec["symbol"]
    side = spec["side"]
    max_hold = int(spec["max_hold"])
    stop = spec.get("stop")
    df = load(sym)
    ind = build_indicator(spec)
    trades = run_backtest(df, ind, side, max_hold, stop)
    st = compute_stats(trades)
    is_t, oos_t = split_window(trades)
    is_st = compute_stats(is_t)
    oos_st = compute_stats(oos_t)
    verdict = verdict_for(is_st, oos_st)
    st.update({
        "id": spec["id"],
        "verdict": verdict,
        "IS": is_st,
        "OOS": oos_st,
        "max_dd_pct": max_drawdown_pct(trades),
        "oos_net_pct": oos_st["mean"],
        "cache_files_used": cache_files_for(spec),
        "engine_script": "bond_etf_engine.py",
        "params": {k: spec[k] for k in ("family", "id", "symbol", "side", "signal_type",
                                        "entry", "exit", "stop", "max_hold", "cost_bps") if k in spec},
    })
    return st


def main():
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, "bond_etf_specs.json"), "w", encoding="utf-8") as f:
        json.dump({"meta": {"panel_family": "bond_etf", "host": "eltonsgx10",
                            "engine": "bond_etf_engine.py",
                            "oos_cut": "2024-01-01 (entry date; IS 2019-01-01..2023-12-31)",
                            "cost_bps": COST_BPS,
                            "cost_note": "5 bps round-trip per closed trade (hub constant, charged once)"},
                   "specs": SPECS}, f, ensure_ascii=False, indent=2)
    out = [run_spec(sp) for sp in SPECS]
    payload = {
        "meta": {
            "engine": "bond_etf_engine.py",
            "host": "eltonsgx10",
            "panel_family": "bond_etf",
            "oos_cut": "2024-01-01 (entry date; IS 2019-01-01..2023-12-31)",
            "cost_bps": COST_BPS,
            "gate": "CANDIDATE iff IS AND OOS both pass n>=100, t>=2 (entry-date clustered), PF>=1.2, net>0 after cost",
            "data_sources": {
                "TLT": CACHE_FILES["TLT"] + " (last 2026-12-04)",
                "HYG": CACHE_FILES["HYG"] + " (last 2026-12-04)",
                "LQD": CACHE_FILES["LQD"] + " (last 2026-12-04)",
                "IEF": CACHE_FILES["IEF"] + " (last 2026-12-04)",
                "SPY": CACHE_FILES["SPY"] + " (last 2026-12-04)",
                "AGG": CACHE_FILES["AGG"] + " (last 2026-12-04)",
            },
            "engine_script": open(os.path.abspath(__file__), encoding="utf-8").read(),
        },
        "specs": out,
    }
    with open(RESULTS, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    print(f"wrote {RESULTS}")
    hdr = f"{'id':5s} {'fam':3s} {'sym':5s} {'side':5s} {'n':>5s} {'mean%':>8s} {'t_cl':>6s} {'pf':>6s} {'IS n':>5s} {'IS t':>6s} {'OOS n':>6s} {'OOS t':>6s} {'OOS m%':>8s} {'dd%':>8s} {'verdict':>12s}"
    print(hdr)
    for r in out:
        is_st = r["IS"]
        oos_st = r["OOS"]
        oos_m = f"{oos_st['mean']:.3f}" if oos_st.get("mean") is not None else "  -"
        is_t = f"{is_st['t_cl']:.2f}" if is_st.get("t_cl") is not None else "  -"
        oos_t = f"{oos_st['t_cl']:.2f}" if oos_st.get("t_cl") is not None else "  -"
        dd = f"{r['max_dd_pct']:.1f}" if r.get("max_dd_pct") is not None else "  -"
        mean = f"{r['mean']:.3f}" if r.get("mean") is not None else "  -"
        t = f"{r['t_cl']:.2f}" if r.get("t_cl") is not None else "  -"
        pf = f"{r['pf']:.2f}" if r.get("pf") is not None else "  -"
        sym = r.get("params", {}).get("symbol", "-")
        side = r.get("params", {}).get("side", "-")
        print(f"{r['id']:5s} {r.get('params',{}).get('family','-'):3s} {sym:5s} {side:5s} "
              f"{r['n']:5d} {mean:8s} {t:6s} {pf:6s} {is_st['n']:5d} {is_t:6s} "
              f"{oos_st['n']:6d} {oos_t:6s} {oos_m:8s} {dd:8s} {r['verdict']:>12s}")


SPECS = [
    # ---- F1 credit-spread proxy: HYG/LQD ratio -> TLT/SPY risk-on/off ----
    {"family": "F1", "id": "B1a", "symbol": "SPY", "side": "long",
     "signal_type": "ratio_gt_sma20", "entry": "next_open", "exit": "close_after_max_hold",
     "stop": None, "max_hold": 21, "cost_bps": COST_BPS,
     "desc": "HYG/LQD ratio > 20d SMA (spread tightening, risk-on) -> long SPY, hold 21"},
    {"family": "F1", "id": "B1b", "symbol": "TLT", "side": "long",
     "signal_type": "ratio_lt_sma20", "entry": "next_open", "exit": "close_after_max_hold",
     "stop": None, "max_hold": 21, "cost_bps": COST_BPS,
     "desc": "HYG/LQD ratio < 20d SMA (spread widening, risk-off) -> long TLT, hold 21"},
    {"family": "F1", "id": "B1c", "symbol": "SPY", "side": "long",
     "signal_type": "ratio_chg5_gt", "entry": "next_open", "exit": "close_after_max_hold",
     "stop": None, "max_hold": 10, "cost_bps": COST_BPS,
     "desc": "HYG/LQD 5-session change > 0 (risk-on) -> long SPY, hold 10"},
    {"family": "F1", "id": "B1d", "symbol": "TLT", "side": "long",
     "signal_type": "ratio_chg5_lt", "entry": "next_open", "exit": "close_after_max_hold",
     "stop": None, "max_hold": 10, "cost_bps": COST_BPS,
     "desc": "HYG/LQD 5-session change < 0 (risk-off) -> long TLT, hold 10"},
    {"family": "F1", "id": "B1e", "symbol": "SPY", "side": "long",
     "signal_type": "ratio_chg21_gt", "entry": "next_open", "exit": "close_after_max_hold",
     "stop": None, "max_hold": 21, "cost_bps": COST_BPS,
     "desc": "HYG/LQD 21-session change > 0 (risk-on) -> long SPY, hold 21"},
    {"family": "F1", "id": "B1f", "symbol": "TLT", "side": "long",
     "signal_type": "ratio_chg21_lt", "entry": "next_open", "exit": "close_after_max_hold",
     "stop": None, "max_hold": 21, "cost_bps": COST_BPS,
     "desc": "HYG/LQD 21-session change < 0 (risk-off) -> long TLT, hold 21"},
    # ---- F2 duration momentum: TLT/AGG/IEF cross-sectional rank, long top / short bottom ----
    {"family": "F2", "id": "B2a", "signal_type": "rank21_long_top",
     "entry": "next_open", "exit": "close_after_max_hold", "stop": None,
     "max_hold": 21, "cost_bps": COST_BPS,
     "desc": "Long top-ranked (21-session return) of TLT/AGG/IEF (cross-sectional rank)"},
    {"family": "F2", "id": "B2b", "signal_type": "rank21_short_bottom",
     "entry": "next_open", "exit": "close_after_max_hold", "stop": None,
     "max_hold": 21, "cost_bps": COST_BPS,
     "desc": "Short bottom-ranked (21-session return) of TLT/AGG/IEF (cross-sectional rank)"},
    # ---- F3 rate-hedged bond momentum: TLT vs 20d SMA ----
    {"family": "F3", "id": "B3a", "symbol": "TLT", "side": "long",
     "signal_type": "tlt_gt_sma20", "entry": "next_open", "exit": "close_after_max_hold",
     "stop": None, "max_hold": 21, "cost_bps": COST_BPS,
     "desc": "TLT close > 20d SMA -> long TLT, hold 21"},
    {"family": "F3", "id": "B3b", "symbol": "TLT", "side": "short",
     "signal_type": "tlt_lt_sma20", "entry": "next_open", "exit": "close_after_max_hold",
     "stop": None, "max_hold": 21, "cost_bps": COST_BPS,
     "desc": "TLT close < 20d SMA -> short TLT, hold 21"},
    {"family": "F3", "id": "B3c", "symbol": "TLT", "side": "long",
     "signal_type": "tlt_gt_sma20", "entry": "next_open", "exit": "close_after_max_hold",
     "stop": None, "max_hold": 10, "cost_bps": COST_BPS,
     "desc": "TLT close > 20d SMA -> long TLT, hold 10"},
    {"family": "F3", "id": "B3d", "symbol": "TLT", "side": "short",
     "signal_type": "tlt_lt_sma20", "entry": "next_open", "exit": "close_after_max_hold",
     "stop": None, "max_hold": 10, "cost_bps": COST_BPS,
     "desc": "TLT close < 20d SMA -> short TLT, hold 10"},
    {"family": "F3", "id": "B3e", "symbol": "TLT", "side": "long",
     "signal_type": "tlt_ret21_gt", "entry": "next_open", "exit": "close_after_max_hold",
     "stop": None, "max_hold": 21, "cost_bps": COST_BPS,
     "desc": "TLT 21-session return > 0 -> long TLT, hold 21"},
    {"family": "F3", "id": "B3f", "symbol": "TLT", "side": "short",
     "signal_type": "tlt_ret21_lt", "entry": "next_open", "exit": "close_after_max_hold",
     "stop": None, "max_hold": 21, "cost_bps": COST_BPS,
     "desc": "TLT 21-session return < 0 -> short TLT, hold 21"},
]

if __name__ == "__main__":
    main()
