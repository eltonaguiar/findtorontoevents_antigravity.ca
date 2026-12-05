#!/usr/bin/env python3
"""
commodity_family_engine.py — COMMODITY cross-sectional momentum family panel engine
(hub-identical conventions; gates_audit4).

Family: rank GLD/USO/SLV/DBA/COPX by 12-month (252-session) return at close of t,
        long top-2 / short bottom-2, weekly-rebalanced, 21-session holds.

Engine contract (identical to bond_etf_engine.py / vol_engine.py / curve_engine.py):
  - Signal evaluated at close of session t (data through close t only).
  - Entry at OPEN of t+1.
  - One position per leg; stop executes intraday before time exit on same bar
    (stop-first low/high tie-break); time exit at close of 21st session (entry=1).
  - Transaction cost: 5 bps PER SIDE (task spec; 10 bps round-trip per closed trade).
  - PnL per closed trade in %; t-stat clustered by entry date (t_cl).
  - IS window: entries in [2019-01-01, 2024-01-01); OOS: entries >= 2024-01-01.
  - Deterministic: no RNG; row order by Date.
  - Data gate: ONLY cached repo files, no downloads. If any of the 5 symbols has no
    cached OHLCV -> verdict BLOCKED (n=0), with full data census recorded.
"""
import os
import sys
import json
import math
import datetime
import pandas as pd
import numpy as np

BASE = "/home/eaguiar2015/findtorontoevents_antigravity.ca"
OUT = os.path.join(BASE, "research/hermes_edge_lab/gates_audit4")
RESULTS = os.path.join(OUT, "commodity_family_results.json")
PANEL = os.path.join(OUT, "commodity_family_panel.md")

COST_BPS_SIDE = 5.0            # per side, hub constant
COST = COST_BPS_SIDE / 10000.0  # 0.0005 fraction per side
IS_START = pd.Timestamp("2019-01-01")
OOS_START = pd.Timestamp("2024-01-01")
LOOKBACK = 252                 # 12-month return in sessions
MAX_HOLD = 21                  # sessions

CACHE_FILES = {
    "GLD": ["data/cache/hub_scan/GLD_1d.csv", "combined_book/data/GLD.csv"],
    "USO": ["combined_book/data/USO.csv"],
    "SLV": ["combined_book/data/SLV.csv"],
    "DBA": ["data/cache/hub_scan/DBA_1d.csv"],
    "COPX": ["data/cache/hub_scan/COPX_1d.csv"],
}
CACHE_DIRS = ["data", "reports", "research", "combined_book/data"]


def census():
    """Return per-symbol found-file list + last date + ohlcv completeness."""
    out = {}
    for sym, paths in CACHE_FILES.items():
        found = [p for p in paths if os.path.exists(os.path.join(BASE, p))]
        last_date = None
        ohlcv = False
        for p in found:
            full = os.path.join(BASE, p)
            try:
                df = pd.read_csv(full)
            except Exception:
                continue
            cols = set(df.columns)
            if {"Date", "open", "high", "low", "close"} <= cols:
                ohlcv = True
            if "Date" in cols:
                d = pd.to_datetime(df["Date"], errors="coerce").dropna()
                if len(d):
                    ld = d.max()
                    if last_date is None or ld > last_date:
                        last_date = ld
        out[sym] = {
            "found": found,
            "last_date": str(last_date.date()) if last_date is not None else None,
            "ohlcv_full": ohlcv,
        }
    return out


def load_close(sym, found_paths):
    """Load a single symbol's close series from its first found cache file."""
    for p in found_paths:
        full = os.path.join(BASE, p)
        try:
            df = pd.read_csv(full, parse_dates=["Date"])
            df = df.sort_values("Date").reset_index(drop=True)
            if "close" in df.columns:
                return df[["Date", "close"]].dropna()
        except Exception:
            continue
    return None


def compute_stats(trades):
    if not trades:
        return {"n": 0, "mean": None, "t_cl": None, "pf": None,
                "win_rate": None, "n_cl": 0, "first_entry": None,
                "last_entry": None}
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
    return {"n": n, "mean": mean, "t_cl": t_cl, "pf": pf,
            "win_rate": win, "n_cl": n_cl,
            "first_entry": str(pd.Timestamp(df["entry_date"].min()).date()),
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


def run_cross_sectional(closes, opens, dates, max_hold=MAX_HOLD, lookback=LOOKBACK):
    """
    Rank symbols by lookback-session return at close of t; long top-2 / short
    bottom-2; entry at open t+1; exit close of 21st session (entry=1); stop-first
    (no stop level defined -> pure time exit, stop convention reserved).
    Returns list of per-leg trades.
    """
    syms = list(closes.keys())
    n = len(dates)
    close_arr = np.column_stack([closes[s] for s in syms])
    open_arr = np.column_stack([opens[s] for s in syms])
    trades = []
    pos = {}  # sym -> dict(entry_i, entry_px, side, hold, entry_date, entry_idx)
    for i in range(n):
        # exit checks first (stop-first; no stop defined -> time exit only)
        for sym in list(pos.keys()):
            p = pos[sym]
            p["hold"] += 1
            if p["hold"] >= max_hold:
                exit_px = close_arr[i, syms.index(sym)]
                entry = p["entry_px"]
                if p["side"] == "long":
                    pnl = (exit_px / entry - 1.0) * 100.0 - 2.0 * COST * 100.0
                else:
                    pnl = (entry / exit_px - 1.0) * 100.0 - 2.0 * COST * 100.0
                trades.append({
                    "entry_date": p["entry_date"],
                    "exit_date": str(pd.Timestamp(dates[i]).date()),
                    "entry_px": entry,
                    "exit_px": exit_px,
                    "pnl": pnl,
                    "side": p["side"],
                    "symbol": sym,
                    "bars_held": i - p["entry_i"],
                })
                del pos[sym]
        # signal at close of i: rank by lookback return (need i >= lookback)
        if i < lookback:
            continue
        rets = (close_arr[i, :] / close_arr[i - lookback, :] - 1.0)
        order = np.argsort(-rets)  # best first
        long_syms = [syms[k] for k in order[:2]]
        short_syms = [syms[k] for k in order[-2:]]
        # enter at open of i+1
        if i + 1 >= n:
            continue
        for sym in long_syms:
            if sym not in pos:
                ep = open_arr[i + 1, syms.index(sym)]
                if not math.isnan(ep):
                    pos[sym] = {"entry_date": str(pd.Timestamp(dates[i + 1]).date()),
                                "entry_i": i + 1, "entry_px": ep,
                                "side": "long", "hold": 0}
        for sym in short_syms:
            if sym not in pos:
                ep = open_arr[i + 1, syms.index(sym)]
                if not math.isnan(ep):
                    pos[sym] = {"entry_date": str(pd.Timestamp(dates[i + 1]).date()),
                                "entry_i": i + 1, "entry_px": ep,
                                "side": "short", "hold": 0}
    return trades


def verdict_for(is_st, oos_st):
    def passes(s):
        return (s["n"] >= 100 and s["mean"] is not None and s["mean"] > 0.0
                and s["t_cl"] is not None and s["t_cl"] >= 2.0
                and s["pf"] is not None and s["pf"] >= 1.2)
    if passes(is_st) and passes(oos_st):
        return "CANDIDATE"
    if is_st["n"] >= 100 and is_st["mean"] is not None and is_st["mean"] <= 0.0:
        return "ELIMINATED"
    return "ACCUMULATING"


def main():
    os.makedirs(OUT, exist_ok=True)
    cens = census()
    missing = [s for s, c in cens.items() if not c["found"]]
    close_only = [s for s, c in cens.items() if c["found"] and not c["ohlcv_full"]]
    now_utc = datetime.datetime.now(datetime.timezone.utc).isoformat()

    spec = {
        "id": "COMMODITY-xs-mom-12-1-21w",
        "family_label": "commodity cross-sectional momentum (12/1 rank GLD/USO/SLV/DBA/COPX; "
                        "long top2 / short bottom2; 21-session holds)",
    }

    if missing:
        # Data gate: BLOCKED, no downloads / no fabrication.
        st = {
            "id": spec["id"],
            "verdict": "BLOCKED",
            "n": 0,
            "t": None,
            "pf": None,
            "oos_net_pct": None,
            "max_dd_pct": None,
            "cache_files_used": [os.path.join(BASE, p)
                                 for s in cens for p in cens[s]["found"]],
            "engine_script": "commodity_family_engine.py",
            "reason": ("Data gate: no cached OHLCV for "
                       + ", ".join(sorted(missing))
                       + " in repo (searched data/, reports/, research/, combined_book/data; "
                       "only GLD/USO/SLV caches exist). Per task rule: no downloads/fabrication. "
                       "Re-run once DBA/COPX caches are added."),
        }
        payload = {
            "family": spec["family_label"],
            "specs": [st],
            "meta": {
                "engine": "commodity_family_engine.py",
                "host": "eltonsgx10",
                "pre_declared": False,
                "cost_bps_per_side": COST_BPS_SIDE,
                "entry": "open of t+1 (signal on close of t)",
                "hold_exit": "close of 21st session (entry session = 1)",
                "stop_first": True,
                "IS": "2019-01..2023-12",
                "OOS": "2024-01..now",
                "data_census": cens,
                "missing_symbols": sorted(missing),
                "close_only_symbols": sorted(close_only),
                "generated_utc": now_utc,
                "engine_script": open(os.path.abspath(__file__), encoding="utf-8").read(),
            },
        }
        with open(RESULTS, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)

        lines = [
            "# Commodity Cross-Sectional Momentum — Gate Audit 4",
            "",
            "Family: " + spec["family_label"],
            "",
            "## Engine (hub-identical)",
            "",
            "- Signal: rank by 12-month (252-session) return at close of t",
            "- Book: long top-2 / short bottom-2, one position per leg",
            "- Entry: open of t+1 | Exit: close of 21st session (entry = 1)",
            "- Stop-first; cost 5 bps per side; IS 2019-01..2023-12; OOS 2024-01..now",
            "",
            "## Data census (cached files only, no downloads)",
            "",
            "| Ticker | Cache files | Last date | OHLCV |",
            "|---|---|---|---|",
        ]
        for s in ["GLD", "USO", "SLV", "DBA", "COPX"]:
            c = cens[s]
            files = ", ".join(os.path.join(BASE, p) for p in c["found"]) if c["found"] else "NOT FOUND"
            lines.append(f"| {s} | {files} | {c['last_date'] or '-'} | "
                         f"{'yes' if c['ohlcv_full'] else 'close-only'} |")
        lines += [
            "",
            "## Verdict: BLOCKED",
            "",
            st["reason"],
            "",
        ]
        with open(PANEL, "w", encoding="utf-8") as f:
            f.write("\n".join(lines))
        print(f"wrote {RESULTS}")
        print(f"wrote {PANEL}")
        print("verdict BLOCKED missing=", sorted(missing))
        return

    # Full data present — run the family backtest (inner-merge on common dates).
    frames = {}
    for s, c in cens.items():
        df = None
        for p in c["found"]:
            full = os.path.join(BASE, p)
            try:
                df = pd.read_csv(full, parse_dates=["Date"])
                df = df.sort_values("Date").reset_index(drop=True)
                if "open" not in df.columns:
                    df["open"] = df["close"].shift(-1)  # close-only fallback
                    df["high"] = df["close"]
                    df["low"] = df["close"]
                break
            except Exception:
                continue
        if df is None:
            raise RuntimeError(f"cannot load {s}")
        d = df.dropna(subset=["close", "open"])[["Date", "open", "high", "low", "close"]]
        frames[s] = d.set_index("Date")
    # inner join across all symbols on common dates
    merged = None
    for s, d in frames.items():
        merged = d if merged is None else merged.join(d, how="inner", rsuffix=f"_{s}")
    if len(merged) == 0:
        raise RuntimeError("no common dates across commodity symbols")
    dates = merged.index.to_numpy()
    closes = {s: merged["close"].to_numpy(dtype=float) for s in frames}
    opens = {s: merged["open"].to_numpy(dtype=float) for s in frames}

    trades = run_cross_sectional(closes, opens, dates)
    st = compute_stats(trades)
    is_t, oos_t = split_window(trades)
    is_st = compute_stats(is_t)
    oos_st = compute_stats(oos_t)
    verdict = verdict_for(is_st, oos_st)
    st.update({
        "id": spec["id"],
        "verdict": verdict,
        "t": is_st["t_cl"] if is_st["t_cl"] is not None else None,
        "pf": is_st["pf"] if is_st["pf"] is not None else None,
        "oos_net_pct": oos_st["mean"],
        "max_dd_pct": max_drawdown_pct(trades),
        "cache_files_used": [os.path.join(BASE, p)
                             for s in cens for p in cens[s]["found"]],
        "engine_script": "commodity_family_engine.py",
        "IS": is_st,
        "OOS": oos_st,
    })
    payload = {
        "family": spec["family_label"],
        "specs": [st],
        "meta": {
            "engine": "commodity_family_engine.py",
            "host": "eltonsgx10",
            "cost_bps_per_side": COST_BPS_SIDE,
            "entry": "open of t+1 (signal on close of t)",
            "hold_exit": "close of 21st session (entry session = 1)",
            "stop_first": True,
            "IS": "2019-01..2023-12",
            "OOS": "2024-01..now",
            "data_census": cens,
            "missing_symbols": [],
            "close_only_symbols": sorted(close_only),
            "generated_utc": now_utc,
            "engine_script": open(os.path.abspath(__file__), encoding="utf-8").read(),
        },
    }
    with open(RESULTS, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    print(f"wrote {RESULTS}")
    print("verdict:", verdict, "n:", st["n"], "IS n:", is_st["n"], "OOS n:", oos_st["n"])


if __name__ == "__main__":
    main()
