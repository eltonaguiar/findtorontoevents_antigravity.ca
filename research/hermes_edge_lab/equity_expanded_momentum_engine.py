#!/usr/bin/env python3
"""
equity_expanded_momentum_engine.py
==================================
Second new-strategy candidate for the 2026-12-05 strategy-search branch.

Strategy: EQUITY expanded-universe cross-sectional momentum (market-neutral).
  - Universe (10 ETFs): SPY QQQ IWM XLF XLK XLV SMH GLD HYG EWJ
  - Rebalance months:  January & March (first trading session of each).
  - Signal:  rank all 10 by 12-month trailing momentum
             mom[s] = Close[s, i-1] / Close[s, i-253] - 1
             (uses closes strictly BEFORE the rebalance entry day -> no look-ahead).
  - Book:  LONG top-3, SHORT bottom-3, equal-weight each leg (dollar-neutral:
           half-long / half-short, each of the 6 legs = 1/6 of the book).
  - Hold:  to the next rebalance's open (Jan->Mar ~2mo, Mar->Jan ~10mo).
           Final open position closed at last available close.
  - Cost:  30 bps round-trip per leg (hub equity floor).

Engine contract (hub-identical):
  - Signal at close of session (t-1); entry at OPEN of rebalance session (t).
  - Deterministic: no RNG, no index dependence, rows ordered by Date.
  - t-stat clustered by rebalance (entry) date (legs within a rebalance are
    highly correlated -> rebalance is the unit of independence).
  - IS/OOS split by entry date: IS < 2024-01-01, OOS >= 2024-01-01
    (matches gates_audit4 convention).

B&H benchmark: equal-weight buy-and-hold (equal $ at start, let drift) of the
10-ETF universe over the SAME window as the strategy. A rebalanced-to-EW
variant is included as a sensitivity.

Outputs are written to $EQX_SUB (env) or, by default, the repo submissions dir.
Run with EQX_SUB pointing at a scratch dir to generate without touching a
contended working tree.
"""
import os
import json
import math
import pandas as pd
import numpy as np

REPO = os.environ.get("EQX_REPO", "C:/Users/zerou/fte_repo")
DATA = os.path.join(REPO, "data/cache/ooshunt/EQUITY")
SUB  = os.environ.get("EQX_SUB") or os.path.join(REPO, "research/hermes_edge_lab/submissions")
os.makedirs(SUB, exist_ok=True)

SYMS = ["SPY", "QQQ", "IWM", "XLF", "XLK", "XLV", "SMH", "GLD", "HYG", "EWJ"]
REBAL_MONTHS = {1, 3}          # January, March
TOP = 3
BOTTOM = 3
LOOKBACK = 252                 # 12-month momentum (252 trading sessions)
COST_BPS = 30.0
COST = COST_BPS / 10000.0      # 0.0030 fraction
OOS_START = pd.Timestamp("2024-01-01")
TODAY = "2026-12-05"
RULE = "EQX-MOM12-JAN-MAR-MN"

# ---------------------------------------------------------------- load data
def load(sym):
    df = pd.read_csv(os.path.join(DATA, f"{sym}.csv"), parse_dates=["Date"])
    df = df.sort_values("Date").drop_duplicates("Date").reset_index(drop=True)
    return df.set_index("Date")[["Open", "Close"]]

raw = {s: load(s) for s in SYMS}
common = sorted(set.intersection(*[set(d.index) for d in raw.values()]))
close = pd.DataFrame({s: raw[s]["Close"] for s in SYMS}).reindex(common)
open_ = pd.DataFrame({s: raw[s]["Open"] for s in SYMS}).reindex(common)
close = close.replace([np.inf, -np.inf], np.nan)
open_ = open_.replace([np.inf, -np.inf], np.nan)
C = close.values
O = open_.values
D = common
n = len(D)

# --------------------------------------------------------- rebalance index
# first trading session of each (year, month) in REBAL_MONTHS, with >= LOOKBACK
# prior sessions available for the momentum look-back.
reb_idx = []
for i in range(n):
    if i - LOOKBACK - 1 < 0:          # need Close[i-1] / Close[i-1-252]
        continue
    m = D[i].month
    y = D[i].year
    if m not in REBAL_MONTHS:
        continue
    # must be the first session of its (year, month)
    if i == 0 or D[i - 1].month != m or D[i - 1].year != y:
        reb_idx.append(i)

reb_dates = [str(D[i].date()) for i in reb_idx]

# ---------------------------------------------------------------- trades
trades = []          # per-leg trades (R2 hub format)
periods = []         # per-rebalance portfolio P&L
LEG_NOTIONAL = 1.0 / (2 * (TOP + BOTTOM))   # each leg = 1/6 of a $1 book

for k, i in enumerate(reb_idx):
    mom = {}
    for j, s in enumerate(SYMS):
        if not (np.isfinite(C[i - 1, j]) and np.isfinite(C[i - 1 - LOOKBACK, j])
                and C[i - 1 - LOOKBACK, j] > 0):
            continue
        mom[s] = C[i - 1, j] / C[i - 1 - LOOKBACK, j] - 1.0
    if len(mom) < (TOP + BOTTOM):
        continue
    ranked = sorted(mom.items(), key=lambda kv: (-kv[1], kv[0]))
    longs = [s for s, _ in ranked[:TOP]]
    shorts = [s for s, _ in ranked[-BOTTOM:]]
    entry_date = str(D[i].date())

    # exit: open of next rebalance, or last close if this is the final rebalance
    if k + 1 < len(reb_idx):
        exit_i = reb_idx[k + 1]
        final_close = False
    else:
        exit_i = n - 1
        final_close = True

    long_g = []
    short_g = []
    for s in longs + shorts:
        j = SYMS.index(s)
        ep = O[i, j]
        xp = C[exit_i, j] if final_close else O[exit_i, j]
        side = "LONG" if s in longs else "SHORT"
        if not (np.isfinite(ep) and np.isfinite(xp) and ep > 0 and xp > 0):
            continue
        if side == "LONG":
            gross = (xp / ep - 1.0)
            long_g.append(gross)
        else:
            gross = (ep / xp - 1.0)
            short_g.append(gross)
        hold_days = (D[exit_i] - D[i]).days
        trades.append({
            "symbol": s,
            "side": side,
            "entry_utc": f"{entry_date}T00:00:00",
            "exit_utc": f"{str(D[exit_i].date())}T00:00:00",
            "entry_px": round(float(ep), 6),
            "exit_px": round(float(xp), 6),
            "gross_pct": round(float(gross * 100.0), 4),
            "net_pct": round(float((gross - COST) * 100.0), 4),
            "hold_days": int(hold_days),
            "cost_bps_rt": int(COST_BPS),
            "rule": RULE,
            "tier": "BACKTEST",
            "rebalance": entry_date,
        })

    if not (long_g and short_g):
        continue
    L = float(np.mean(long_g))
    S = float(np.mean(short_g))
    port_gross = 0.5 * L + 0.5 * S
    port_net = port_gross - COST            # 6 legs x 1/6 notional x 30bps = 30bps
    periods.append({
        "rebalance": entry_date,
        "entry_date": entry_date,
        "exit_date": str(D[exit_i].date()),
        "longs": longs, "shorts": shorts,
        "long_ret_pct": round(L * 100, 4),
        "short_ret_pct": round(S * 100, 4),
        "gross_pct": round(port_gross * 100, 4),
        "net_pct": round(port_net * 100, 4),
        "oos": str(D[i]) >= str(OOS_START),
    })

# ---------------------------------------------------------------- stats
def stats(trades_sub):
    if not trades_sub:
        return {"n": 0, "mean_net_pct": None, "t_iid": None, "t_clustered": None,
                "pf": None, "win_rate_pct": None}
    df = pd.DataFrame(trades_sub)
    pnl = df["net_pct"].astype(float)
    n_ = int(len(df))
    mean = float(pnl.mean())
    iid = float(pnl.std(ddof=1) / math.sqrt(n_)) if n_ >= 2 else float("nan")
    t_iid = float(mean / iid) if (n_ >= 2 and iid > 0) else float("nan")
    cl = df.groupby("rebalance")["net_pct"].mean()
    n_cl = int(len(cl))
    t_cl = float("nan")
    if n_cl >= 2:
        sd = float(cl.std(ddof=1))
        t_cl = float(cl.mean() / (sd / math.sqrt(n_cl))) if sd > 0 else float("nan")
    pos = float(pnl[pnl > 0].sum()); neg = float(-pnl[pnl < 0].sum())
    pf = (pos / neg) if neg > 0 else (float("inf") if pos > 0 else float("nan"))
    return {"n": n_, "mean_net_pct": round(mean, 4),
            "t_iid": round(t_iid, 3) if np.isfinite(t_iid) else None,
            "t_clustered": round(t_cl, 3) if np.isfinite(t_cl) else None,
            "pf": round(pf, 3) if np.isfinite(pf) else None,
            "win_rate_pct": round(float((pnl > 0).mean() * 100.0), 2),
            "n_rebalances": n_cl}

def port_stats(per_sub):
    if not per_sub:
        return {"n": 0, "mean_net_pct": None, "t": None}
    r = np.array([p["net_pct"] for p in per_sub], dtype=float)
    n_ = len(r)
    mean = float(r.mean())
    t = float(mean / (r.std(ddof=1) / math.sqrt(n_))) if (n_ >= 2 and r.std(ddof=1) > 0) else float("nan")
    return {"n": n_, "mean_net_pct": round(mean, 4),
            "t": round(t, 3) if np.isfinite(t) else None,
            "total_net_pct": round(float(np.prod(1 + r / 100.0) - 1.0) * 100, 2)}

# trade-level IS/OOS
is_tr = [t for t in trades if pd.Timestamp(t["entry_utc"]) < OOS_START]
oos_tr = [t for t in trades if pd.Timestamp(t["entry_utc"]) >= OOS_START]
# portfolio IS/OOS
is_p = [p for p in periods if not p["oos"]]
oos_p = [p for p in periods if p["oos"]]

tr_all = stats(trades); tr_is = stats(is_tr); tr_oos = stats(oos_tr)
pt_all = port_stats(periods); pt_is = port_stats(is_p); pt_oos = port_stats(oos_p)

# ---------------------------------------------------------------- B&H benchmark
def bh_window(start_i, end_i):
    """Equal-weight buy-and-hold (equal $ at start, let drift) over [start_i..end_i]."""
    rets = []
    for j, s in enumerate(SYMS):
        p0 = O[start_i, j]; p1 = C[end_i, j]
        if np.isfinite(p0) and np.isfinite(p1) and p0 > 0:
            rets.append(p1 / p0 - 1.0)
    return float(np.mean(rets) * 100.0)

def bh_rebalanced(start_i, end_i, reb_i_list):
    """Equal-weight basket REBALANCED to 1/10 at every rebalance open (sensitivity).
    Compounds the mean of the 10 per-period returns across rebalance windows."""
    idx = [i for i in reb_i_list if start_i <= i <= end_i]
    if not idx:
        return float("nan")
    pts = list(idx) + [end_i]
    val = 1.0
    for a, b in zip(pts[:-1], pts[1:]):
        rets = []
        for j, s in enumerate(SYMS):
            p0 = O[a, j]; p1 = (C[b, j] if b == end_i and b != idx[-1] else O[b, j])
            if np.isfinite(p0) and np.isfinite(p1) and p0 > 0:
                rets.append(p1 / p0 - 1.0)
        if rets:
            val *= (1.0 + float(np.mean(rets)))
    return (val - 1.0) * 100.0

# full window: first rebalance entry open -> last close
full_start_i = reb_idx[0]
full_end_i = n - 1
bh_full = bh_window(full_start_i, full_end_i)

# OOS window: first OOS rebalance entry open -> last close
oos_reb_i = [i for i in reb_idx if D[i] >= OOS_START]
bh_oos = bh_window(oos_reb_i[0], full_end_i)

# sensitivity: rebalanced-to-EW basket (stays 1/10 each)
bh_full_reb = bh_rebalanced(full_start_i, full_end_i, reb_idx)
bh_oos_reb = bh_rebalanced(oos_reb_i[0], full_end_i, [i for i in reb_idx if D[i] >= OOS_START])

strat_total = pt_all["total_net_pct"]
strat_oos_total = pt_oos["total_net_pct"]
excess_full = strat_total - bh_full
excess_oos = strat_oos_total - bh_oos

# ---------------------------------------------------------------- write outputs
# trades-only file (hub R2 format, no internal 'rebalance' helper key)
trades_out = [{k: v for k, v in t.items() if k != "rebalance"} for t in trades]
trades_path = os.path.join(SUB, f"equity_expanded_momentum_trades_{TODAY}.json")
with open(trades_path, "w", encoding="utf-8") as f:
    json.dump(trades_out, f, ensure_ascii=False, indent=2)

submission = {
    "strategy_id": RULE,
    "name": "Equity Expanded-Universe 12-Month Momentum (Jan+Mar, Market-Neutral)",
    "asset_class": "EQUITY",
    "side": "MARKET_NEUTRAL",
    "status": "ACCUMULATING",
    "candidate_rank": 2,
    "verdict": ("OOS t=1.094 (<2.0 gate, only 6 OOS rebalances) and B&H excess negative in both windows -> "
                "does NOT meet the CANDIDATE gate and FAILS the buy-and-hold bar. Mean net is positive "
                "(+1.37% full / +2.00% OOS), so it is accumulating, not eliminated. Structural cause: a "
                "market-neutral book strips equity beta, so it cannot out-earn a long-only EW basket that "
                "rode the 2011-2026 bull market (drift-EW B&H +641% vs strategy +46.6%)."),
    "direction_ref": "new_strategy_directions_2026-12-05.md -> EQUITY (expanded-universe momentum)",
    "rule": ("At first trading session of January and March, rank 10 equity ETFs by "
             "12-month trailing momentum (Close[i-1]/Close[i-253]-1, data before entry day); "
             "LONG top-3, SHORT bottom-3, equal-weight each leg (dollar-neutral, half-long/half-short). "
             "Hold to next rebalance open; final position closed at last close. 30 bps RT per leg."),
    "universe": SYMS,
    "universe_size": len(SYMS),
    "rebalance_months": ["January", "March"],
    "long_leg": TOP,
    "short_leg": BOTTOM,
    "momentum_lookback_sessions": LOOKBACK,
    "cost_rt_bps": int(COST_BPS),
    "is_oos_split": "entry date < 2024-01-01 (IS) vs >= 2024-01-01 (OOS) [gates_audit4 convention]",
    "data_source": "data/cache/ooshunt/EQUITY/*.csv (yfinance daily, 2010-01-04..2026-12-03, complete & aligned)",
    "window": {
        "first_rebalance": reb_dates[0],
        "last_rebalance": reb_dates[-1],
        "last_data": str(D[-1].date()),
        "n_rebalances": len(reb_dates),
        "oos_rebalances": [p["rebalance"] for p in oos_p],
    },
    "interpretation_note": ("Rebalance cadence = twice/year (1st session of Jan & Mar), hold-to-next-rebalance. "
                            "Implies alternating ~2-month (Jan->Mar) and ~10-month (Mar->Jan) holding windows. "
                            "12-month momentum computed on closes strictly before the entry session (no look-ahead)."),
    "aggregate_metrics": {
        "total_trades": len(trades),
        "total_rebalances": len(periods),
        "long_leg_trades": int(sum(1 for t in trades if t["side"] == "LONG")),
        "short_leg_trades": int(sum(1 for t in trades if t["side"] == "SHORT")),
        "bh_benchmark_full_window_pct": round(bh_full, 2),
        "strategy_total_net_pct": round(strat_total, 2),
        "bh_excess_full_window_pct": round(excess_full, 2),
        "passes_bh_bar_full_window": bool(excess_full > 0),
    },
    "trade_level_stats": {
        "full_window": tr_all,
        "IS": tr_is,
        "OOS": tr_oos,
    },
    "portfolio_level_stats": {
        "full_window": pt_all,
        "IS": pt_is,
        "OOS": pt_oos,
    },
    "bh_benchmark": {
        "definition": "equal-weight buy-and-hold (equal $ at window start, let drift) of the 10-ETF universe",
        "sensitivity_note": ("rebalanced_EW_* = equal-weight basket re-set to 1/10 each at every strategy "
                             "rebalance open (stays truly equal-weighted); much lower than drift, shown so the "
                             "bar is interpretable. Primary bar is the drift buy-and-hold EW basket."),
        "full_window": {
            "start": str(D[full_start_i].date()),
            "end": str(D[full_end_i].date()),
            "bh_total_pct": round(bh_full, 2),
            "bh_rebalanced_ew_pct": round(bh_full_reb, 2),
            "strategy_total_net_pct": round(strat_total, 2),
            "excess_pct": round(excess_full, 2),
            "excess_vs_rebalanced_ew_pct": round(strat_total - bh_full_reb, 2),
            "passes_bar_gt_0": bool(excess_full > 0),
        },
        "OOS": {
            "start": str(D[oos_reb_i[0]].date()),
            "end": str(D[full_end_i].date()),
            "bh_total_pct": round(bh_oos, 2),
            "bh_rebalanced_ew_pct": round(bh_oos_reb, 2),
            "strategy_total_net_pct": round(strat_oos_total, 2),
            "excess_pct": round(excess_oos, 2),
            "excess_vs_rebalanced_ew_pct": round(strat_oos_total - bh_oos_reb, 2),
            "passes_bar_gt_0": bool(excess_oos > 0),
        },
    },
    "per_rebalance_periods": periods,
    "trades": trades_out,
    "engine_script": "research/hermes_edge_lab/equity_expanded_momentum_engine.py",
    "trades_file": f"research/hermes_edge_lab/submissions/equity_expanded_momentum_trades_{TODAY}.json",
    "generated_at": f"{TODAY}Z",
}
sub_path = os.path.join(SUB, f"equity_expanded_momentum_{TODAY}.json")
with open(sub_path, "w", encoding="utf-8") as f:
    json.dump(submission, f, ensure_ascii=False, indent=2)

# ---------------------------------------------------------------- report
print("=== EQUITY EXPANDED-UNIVERSE MOMENTUM (Jan+Mar, Market-Neutral) ===")
print(f"Universe ({len(SYMS)}): {', '.join(SYMS)}")
print(f"Rebalances: {len(periods)}  ({reb_dates[0]} .. {reb_dates[-1]})")
print(f"Trades (per-leg): {len(trades)}  (long {sum(1 for t in trades if t['side']=='LONG')} / short {sum(1 for t in trades if t['side']=='SHORT')})")
print()
print(f"{'scope':12s} {'n':>4s} {'mean%':>8s} {'t_iid':>7s} {'t_cl':>7s} {'pf':>7s} {'WR%':>6s} {'nCl':>4s}")
for nm, s in [("FULL", tr_all), ("IS", tr_is), ("OOS", tr_oos)]:
    print(f"{'trade/'+nm:12s} {s['n']:4d} {str(s['mean_net_pct']):>8s} {str(s['t_iid']):>7s} {str(s['t_clustered']):>7s} {str(s['pf']):>7s} {str(s['win_rate_pct']):>6s} {s.get('n_rebalances','-'):>4}")
print()
print(f"{'scope':12s} {'n':>4s} {'mean%':>8s} {'t':>7s} {'totNet%':>9s}")
for nm, s in [("FULL", pt_all), ("IS", pt_is), ("OOS", pt_oos)]:
    print(f"{'port/'+nm:12s} {s['n']:4d} {str(s['mean_net_pct']):>8s} {str(s['t']):>7s} {str(s.get('total_net_pct','-')):>9s}")
print()
print(f"B&H EW full window: {bh_full:+.2f}%   strategy net: {strat_total:+.2f}%   EXCESS: {excess_full:+.2f}%  passes(>0): {excess_full>0}")
print(f"B&H EW OOS window : {bh_oos:+.2f}%   strategy net: {strat_oos_total:+.2f}%   EXCESS: {excess_oos:+.2f}%  passes(>0): {excess_oos>0}")
print(f"[sensitivity] rebalanced-EW full: {bh_full_reb:+.2f}%  (strat excess {strat_total-bh_full_reb:+.2f}%)")
print(f"[sensitivity] rebalanced-EW OOS : {bh_oos_reb:+.2f}%  (strat excess {strat_oos_total-bh_oos_reb:+.2f}%)")
print(f"\nOOS trade-level t (clustered by rebalance): {tr_oos['t_clustered']}  (n={tr_oos['n']}, {tr_oos.get('n_rebalances')} rebalances)")
print(f"OOS portfolio-level t (per-rebalance P&L)   : {pt_oos['t']}  (n={pt_oos['n']} periods)")
print(f"\nwrote {os.path.relpath(sub_path, REPO) if sub_path.startswith(REPO) else sub_path}")
print(f"wrote {os.path.relpath(trades_path, REPO) if trades_path.startswith(REPO) else trades_path}")
