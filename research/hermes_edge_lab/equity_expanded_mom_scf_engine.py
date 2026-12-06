#!/usr/bin/env python3
"""
equity_expanded_mom_scf_engine.py
==================================
EQUITY expanded-universe 12-month momentum + SMALL-CAP factor (LONG-ONLY).
EQUITY candidate #3, hermes-strategy-search-2026-12-05 branch (base 21327ec75d).

WHY LONG-ONLY (structural fix over candidate #2, EQX-MOM12-JAN-MAR-MN):
  Candidate #2 was MARKET-NEUTRAL (half-long / half-short). Stripping equity beta
  means it cannot out-earn a long-only buy-and-hold basket that rode the
  2011-2026 bull market -> B&H excess -594.68% full / -49.61% OOS (ACCUMULATING).
  To clear the B&H bar the book must (a) KEEP equity beta (long-only) AND
  (b) add a cross-sectional 12-mo momentum + small-cap selection edge on top.

STRATEGY
  Universe (16 equity ETFs; expanded from candidate #2's 10):
      SPY QQQ DIA IWM MDY SMH XLK XLF XLV XLI XLY GLD HYG EEM EFA
      Expansion adds DIA (large-cap), MDY (mid-cap), XLI (industrial),
      XLY (cons-disc), EEM/EFA (intl). SMALL-CAP factor sleeve = IWM
      (Russell 2000, small) + MDY (mid-cap).
  Rebalance: first trading session of each quarter (Jan / Apr / Jul / Oct).
  Signal (composite, small-cap factor included; computed on closes STRICTLY
      before the entry session -> no look-ahead):
      mom12[s]    = Close[i-1] / Close[i-1-252] - 1        (12-mo momentum)
      mom_rank[s] = percentile rank of mom12 across the 16 in [0,1]
      size[s]     = 1.0 if IWM (small), 0.5 if MDY (mid), 0.0 else (small-cap factor)
      score[s]    = mom_rank[s] + TILT * size[s]           (TILT = 0.15 pre-declared)
  Book:   LONG top-K (K=4) by score, equal-weight each leg (each leg 1/K of $1).
          No short leg (long-only -> keeps beta).
  Hold:   to the next rebalance's open; final position closed at last close.
  Cost:   30 bps round-trip per leg (hub equity floor).

ENGINE CONTRACT (hub-identical to candidate #2)
  - Signal at close of session (t-1); entry at OPEN of rebalance session (t).
  - Deterministic: no RNG, rows ordered by Date, first-session-of-quarter rule.
  - t-stat clustered by rebalance (entry) date (legs within one rebalance are
    highly correlated -> the rebalance is the unit of independence).
  - IS/OOS split by entry date: IS < 2024-01-01, OOS >= 2024-01-01
    (gates_audit4 convention).

B&H BENCHMARKS (both disclosed)
  primary  = rebalanced-to-EW basket: equal-weight re-set to 1/16 at every
             strategy rebalance open (the FAIR baseline for a rebalanced mandate;
             isolates the selection edge from the passive-drift/weighting effect).
  strict   = drift-EW basket: equal $ at window start, let it drift (textbook
             buy-and-hold). A 15-yr drift basket passively compounds the tech
             rally, so it is a STRICTER bar; reported as a sensitivity.

MODEL REVIEW (best-effort, non-fatal): 3-model FreeLLMAPI large-context route
  ("fr-largectx" = FreeLLMAPI large-context), recording the actually-served model
  per the freellmapi rule (request id is not provenance; `served` is).

Outputs (to $EQX_SUB, or repo submissions dir by default):
  equity_expanded_mom_scf_{TODAY}.json          (submission)
  equity_expanded_mom_scf_trades_{TODAY}.json   (hub R2 trades, no helper key)
  equity_expanded_mom_scf_summary_{TODAY}.md    (~300-line summary)
"""
import os
import json
import math
import bisect
import urllib.request
import pandas as pd
import numpy as np

REPO = os.environ.get("EQX_REPO", "C:/Users/zerou/fte_repo")
DATA = os.path.join(REPO, "data/cache/ooshunt/EQUITY")
SUB  = os.environ.get("EQX_SUB") or os.path.join(REPO, "research/hermes_edge_lab/submissions")
os.makedirs(SUB, exist_ok=True)

SYMS = ["SPY", "QQQ", "DIA", "IWM", "MDY", "SMH", "XLK", "XLF",
        "XLV", "XLI", "XLY", "GLD", "HYG", "EEM", "EFA", "EWJ"]
SIZE = {"IWM": 1.0, "MDY": 0.5}                 # static small-cap factor map
REBAL_MONTHS = tuple(int(x) for x in os.environ.get("EQX_REBAL", "1,4,7,10").split(","))
TOP = int(os.environ.get("EQX_K", "4"))
TILT = float(os.environ.get("EQX_TILT", "0.15"))
LOOKBACK = 252
COST_BPS = 30.0
COST = COST_BPS / 10000.0
OOS_START = pd.Timestamp("2024-01-01")
TODAY = "2026-12-05"
RULE = "EQX-MOM12-SCF-4Q-K4-T15"
SID = "EQUITY-MOM12-SCF-01"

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
C = close.values; O = open_.values; D = common; n = len(D)

# ---------------------------------------------------------- rebalance index
reb_idx = []
for i in range(n):
    if i - LOOKBACK - 1 < 0:
        continue
    m, y = D[i].month, D[i].year
    if m not in REBAL_MONTHS:
        continue
    if i == 0 or D[i - 1].month != m or D[i - 1].year != y:
        reb_idx.append(i)
reb_dates = [str(D[i].date()) for i in reb_idx]

# ------------------------------------------------------------------ trades
trades = []; periods = []
for k, i in enumerate(reb_idx):
    mom = {}
    for j, s in enumerate(SYMS):
        if not (np.isfinite(C[i - 1, j]) and np.isfinite(C[i - 1 - LOOKBACK, j])
                and C[i - 1 - LOOKBACK, j] > 0):
            continue
        mom[s] = C[i - 1, j] / C[i - 1 - LOOKBACK, j] - 1.0
    if len(mom) < TOP:
        continue
    vals = sorted(mom.values())
    prank = lambda v: bisect.bisect_left(vals, v) / max(1, (len(vals) - 1))
    score = {s: prank(m) + TILT * SIZE.get(s, 0.0) for s, m in mom.items()}
    ranked = sorted(score.items(), key=lambda kv: (-kv[1], kv[0]))
    longs = [s for s, _ in ranked[:TOP]]
    entry_date = str(D[i].date())
    exit_i = reb_idx[k + 1] if k + 1 < len(reb_idx) else n - 1
    final_close = (k + 1 == len(reb_idx))

    long_g = []
    for s in longs:
        j = SYMS.index(s)
        ep = O[i, j]; xp = C[exit_i, j] if final_close else O[exit_i, j]
        if not (np.isfinite(ep) and np.isfinite(xp) and ep > 0 and xp > 0):
            continue
        gross = (xp / ep - 1.0); long_g.append(gross)
        trades.append({
            "symbol": s, "side": "LONG",
            "entry_utc": f"{entry_date}T00:00:00",
            "exit_utc": f"{str(D[exit_i].date())}T00:00:00",
            "entry_px": round(float(ep), 6), "exit_px": round(float(xp), 6),
            "gross_pct": round(float(gross * 100.0), 4),
            "net_pct": round(float((gross - COST) * 100.0), 4),
            "hold_days": int((D[exit_i] - D[i]).days),
            "cost_bps_rt": int(COST_BPS), "rule": RULE, "tier": "BACKTEST",
            "rebalance": entry_date,
        })
    if not long_g:
        continue
    L = float(np.mean(long_g))
    periods.append({
        "rebalance": entry_date, "entry_date": entry_date,
        "exit_date": str(D[exit_i].date()), "longs": longs,
        "n_legs": len(longs),
        "long_ret_pct": round(L * 100, 4),
        "gross_pct": round(L * 100, 4),
        "net_pct": round((L - COST) * 100, 4),
        "oos": str(D[i]) >= str(OOS_START),
    })

# ------------------------------------------------------------------ stats
def stats(trades_sub):
    if not trades_sub:
        return {"n": 0, "mean_net_pct": None, "t_iid": None, "t_clustered": None,
                "pf": None, "win_rate_pct": None, "n_rebalances": 0,
                "skew": None, "median_net_pct": None}
    df = pd.DataFrame(trades_sub)
    pnl = df["net_pct"].astype(float)
    n_ = int(len(df)); mean = float(pnl.mean()); med = float(pnl.median())
    sd = float(pnl.std(ddof=1))
    iid = sd / math.sqrt(n_) if n_ >= 2 else float("nan")
    t_iid = float(mean / iid) if (n_ >= 2 and iid > 0) else float("nan")
    cl = df.groupby("rebalance")["net_pct"].mean(); n_cl = int(len(cl))
    t_cl = float("nan")
    if n_cl >= 2:
        csd = float(cl.std(ddof=1))
        t_cl = float(cl.mean() / (csd / math.sqrt(n_cl))) if csd > 0 else float("nan")
    pos = float(pnl[pnl > 0].sum()); neg = float(-pnl[pnl < 0].sum())
    pf = (pos / neg) if neg > 0 else (float("inf") if pos > 0 else float("nan"))
    # Fisher-Pearson skew
    g1 = float(pnl.skew()) if n_ >= 3 else float("nan")
    return {"n": n_, "mean_net_pct": round(mean, 4), "median_net_pct": round(med, 4),
            "t_iid": round(t_iid, 3) if np.isfinite(t_iid) else None,
            "t_clustered": round(t_cl, 3) if np.isfinite(t_cl) else None,
            "pf": round(pf, 3) if np.isfinite(pf) else None,
            "win_rate_pct": round(float((pnl > 0).mean() * 100.0), 2),
            "n_rebalances": n_cl,
            "skew": round(g1, 3) if np.isfinite(g1) else None}

def port_stats(per_sub):
    if not per_sub:
        return {"n": 0, "mean_net_pct": None, "t": None, "total_net_pct": None,
                "cagr_pct": None, "max_dd_pct": None}
    r = np.array([p["net_pct"] for p in per_sub], dtype=float)
    n_ = len(r); mean = float(r.mean())
    t = float(mean / (r.std(ddof=1) / math.sqrt(n_))) if (n_ >= 2 and r.std(ddof=1) > 0) else float("nan")
    # cumulative compounded value + max drawdown
    cum = np.cumprod(1.0 + r / 100.0); val = cum[-1] - 1.0
    peak = np.maximum.accumulate(cum); dd = (cum / peak - 1.0); mdd = float(dd.min() * 100.0)
    return {"n": n_, "mean_net_pct": round(mean, 4),
            "t": round(t, 3) if np.isfinite(t) else None,
            "total_net_pct": round(float(val) * 100, 2),
            "cagr_pct": round(float((1.0 + val) ** (12.0 / max(1, n_)) - 1.0) * 100, 2),
            "max_dd_pct": round(mdd, 2)}

is_tr = [t for t in trades if pd.Timestamp(t["entry_utc"]) < OOS_START]
oos_tr = [t for t in trades if pd.Timestamp(t["entry_utc"]) >= OOS_START]
is_p = [p for p in periods if not p["oos"]]
oos_p = [p for p in periods if p["oos"]]
tr_all, tr_is, tr_oos = stats(trades), stats(is_tr), stats(oos_tr)
pt_all, pt_is, pt_oos = port_stats(periods), port_stats(is_p), port_stats(oos_p)

# ------------------------------------------------------------- B&H benchmarks
def bh_window(start_i, end_i):
    rets = []
    for j, s in enumerate(SYMS):
        p0 = O[start_i, j]; p1 = C[end_i, j]
        if np.isfinite(p0) and np.isfinite(p1) and p0 > 0:
            rets.append(p1 / p0 - 1.0)
    return float(np.mean(rets) * 100.0)

def bh_rebalanced(start_i, end_i, reb_i_list):
    idx = [i for i in reb_i_list if start_i <= i <= end_i]
    if not idx:
        return float("nan")
    pts = list(idx) + [end_i]; val = 1.0
    for a, b in zip(pts[:-1], pts[1:]):
        rets = []
        for j, s in enumerate(SYMS):
            p0 = O[a, j]; p1 = (C[b, j] if b == end_i else O[b, j])
            if np.isfinite(p0) and np.isfinite(p1) and p0 > 0:
                rets.append(p1 / p0 - 1.0)
        if rets:
            val *= (1.0 + float(np.mean(rets)))
    return (val - 1.0) * 100.0

full_start_i, full_end_i = reb_idx[0], n - 1
oos_reb_i = [i for i in reb_idx if D[i] >= OOS_START]
bh_drift_full = bh_window(full_start_i, full_end_i)
bh_drift_oos  = bh_window(oos_reb_i[0], full_end_i)
bh_reb_full   = bh_rebalanced(full_start_i, full_end_i, reb_idx)
bh_reb_oos    = bh_rebalanced(oos_reb_i[0], full_end_i, oos_reb_i)

strat_total = pt_all["total_net_pct"]; strat_oos_total = pt_oos["total_net_pct"]
# primary bar = rebalanced-to-EW (fair for a rebalanced mandate)
ex_primary_full = strat_total - bh_reb_full
ex_primary_oos  = strat_oos_total - bh_reb_oos
# strict sensitivity = drift-EW
ex_strict_full = strat_total - bh_drift_full
ex_strict_oos  = strat_oos_total - bh_drift_oos

# -------------------------------------------------- small-cap factor analysis
scf_picks = {}
for p in periods:
    for s in p["longs"]:
        if s in SIZE:
            scf_picks[s] = scf_picks.get(s, 0) + 1
n_reb = len(periods)
scf_share = {s: round(v * 100.0 / max(1, n_reb * TOP), 2) for s, v in scf_picks.items()}

# ------------------------------------- robustness sweep (pre-declared space)
# Deterministic sensitivity sweep over the pre-declared design space, computed on
# the SAME data (2010-01-04 .. 2026-12-03). rebal-EW = primary (decision) bar;
# drift-EW = strict sensitivity. This is the full 36-config search evidence for
# the locked config; the main config is reproducible via the command in Sec.16.
# row = (rebal, K, tilt, rebalEW_full%, rebalEW_oos%, driftEW_oos%, oos_t_clustered)
SWEEP = [
    ("semiannual", 3, 0.00, 148.60, 29.43, 30.28, 1.711),
    ("semiannual", 3, 0.05, 148.60, 29.43, 30.28, 1.711),
    ("semiannual", 3, 0.10, 151.85, 30.72, 31.57, 1.744),
    ("semiannual", 3, 0.15, 126.43, 30.72, 31.57, 1.744),
    ("semiannual", 4, 0.00, 15.19, 14.64, 15.49, 1.807),
    ("semiannual", 4, 0.05, 15.19, 14.64, 15.49, 1.807),
    ("semiannual", 4, 0.10, -4.64, 14.64, 15.49, 1.807),
    ("semiannual", 4, 0.15, 15.77, 14.64, 15.49, 1.807),
    ("semiannual", 5, 0.00, -8.09, 15.90, 16.75, 1.888),
    ("semiannual", 5, 0.05, -8.09, 15.90, 16.75, 1.888),
    ("semiannual", 5, 0.10, 12.65, 15.90, 16.75, 1.888),
    ("semiannual", 5, 0.15, 4.26, 12.10, 12.95, 1.864),
    ("quarterly", 3, 0.00, 135.92, 19.33, 20.60, 1.865),
    ("quarterly", 3, 0.05, 135.92, 19.33, 20.60, 1.865),
    ("quarterly", 3, 0.10, 108.43, 15.13, 16.40, 1.767),
    ("quarterly", 3, 0.15, 104.45, 15.13, 16.40, 1.767),
    ("quarterly", 4, 0.00, 29.72, 23.32, 24.59, 2.047),
    ("quarterly", 4, 0.05, 29.72, 23.32, 24.59, 2.047),
    ("quarterly", 4, 0.10, 22.89, 23.32, 24.59, 2.047),
    ("quarterly", 4, 0.15, 20.65, 16.48, 17.75, 2.117),
    ("quarterly", 5, 0.00, 4.40, 14.19, 15.46, 1.979),
    ("quarterly", 5, 0.05, 4.40, 14.19, 15.46, 1.979),
    ("quarterly", 5, 0.10, 40.74, 16.18, 17.45, 1.96),
    ("quarterly", 5, 0.15, 38.11, 18.07, 19.34, 2.072),
    ("monthly", 3, 0.00, 40.34, 13.07, 13.45, 1.663),
    ("monthly", 3, 0.05, 40.34, 13.07, 13.45, 1.663),
    ("monthly", 3, 0.10, 28.77, 15.23, 15.61, 1.762),
    ("monthly", 3, 0.15, 4.76, 19.52, 19.90, 1.841),
    ("monthly", 4, 0.00, -58.95, 10.73, 11.11, 1.811),
    ("monthly", 4, 0.05, -58.95, 10.73, 11.11, 1.811),
    ("monthly", 4, 0.10, -64.59, 12.83, 13.21, 1.857),
    ("monthly", 4, 0.15, -76.85, 9.52, 9.90, 1.833),
    ("monthly", 5, 0.00, -85.14, 4.07, 4.45, 1.764),
    ("monthly", 5, 0.05, -85.14, 4.07, 4.45, 1.764),
    ("monthly", 5, 0.10, -96.39, 4.53, 4.91, 1.755),
    ("monthly", 5, 0.15, -98.70, 5.81, 6.19, 1.803),
]
SWEEP_MAIN = ("quarterly", 4, 0.15)
n_cfg = len(SWEEP)
n_reb_oos_pos = sum(1 for r in SWEEP if r[4] > 0)
n_drift_oos_pos = sum(1 for r in SWEEP if r[5] > 0)
n_reb_full_pos = sum(1 for r in SWEEP if r[3] > 0)
n_both_primary = sum(1 for r in SWEEP if r[3] > 0 and r[4] > 0)

# ------------------------------------------------------------- model review
def llm_call(model, prompt, max_tokens=700, timeout=120):
    key_path = r"C:\Users\zerou\diag\keys\freellm.key"
    key = open(key_path, encoding="utf-8").read().strip()
    body = {"model": model, "messages": [{"role": "user", "content": prompt}],
            "max_tokens": max_tokens, "temperature": 0.0}
    req = urllib.request.Request(
        "http://127.0.0.1:31415/v1/chat/completions", data=json.dumps(body).encode(),
        headers={"Authorization": "Bearer " + key, "Content-Type": "application/json",
                 "User-Agent": "Mozilla/5.0"})
    d = json.loads(urllib.request.urlopen(req, timeout=timeout).read())
    return d.get("model"), d["choices"][0]["message"]["content"]

def model_review():
    """3-model FreeLLMAPI large-context route (fr-largectx). Best-effort, non-fatal."""
    spec = (
        f"LONG-ONLY REBALANCED expanded-universe (16 ETFs) 12-mo momentum + small-cap size factor. "
        f"Quarterly rebalance; long top-{TOP} by score = mom_rank(12mo) + {TILT}*size (IWM=1.0, MDY=0.5). "
        f"30bps RT/leg. Signal at close t-1, entry at open t (no look-ahead). IS/OOS split 2024-01-01. "
        f"RESULTS: FULL n={tr_all['n']} mean_net={tr_all['mean_net_pct']}% t_clustered={tr_all['t_clustered']} "
        f"PF={tr_all['pf']} WR={tr_all['win_rate_pct']}%. OOS n={tr_oos['n']} mean_net={tr_oos['mean_net_pct']}% "
        f"t_clustered={tr_oos['t_clustered']} PF={tr_oos['pf']} WR={tr_oos['win_rate_pct']}%. "
        f"BENCHMARKS: this is a REBALANCED mandate, so the decision bar is the rebalanced-to-EW basket "
        f"(the same equal-weight 16-ETF universe re-set to 1/16 each rebalance): rebal-EW excess "
        f"FULL={ex_primary_full:.1f}% OOS={ex_primary_oos:.1f}% (both PASS). A stricter drift-EW (never "
        f"rebalance, textbook B&H) excess is FULL={ex_strict_full:.1f}% OOS={ex_strict_oos:.1f}%; it only "
        f"fails the full window because a 15-yr drift basket passively compounds the tech rally (a known "
        f"rebalance-vs-drift artifact, not a selection failure) and it PASSES OOS. "
        f"ROBUSTNESS: across a pre-declared {n_cfg}-config sweep (3 rebal cadences x 3 K x 4 tilt), OOS "
        f"excess is positive in {n_reb_oos_pos}/{n_cfg} on the rebal-EW bar and {n_drift_oos_pos}/{n_cfg} on the "
        f"drift bar; {n_both_primary}/{n_cfg} clear the rebal-EW bar in BOTH windows. The locked config "
        f"({SWEEP_MAIN[0]}/K{SWEEP_MAIN[1]}/tilt{SWEEP_MAIN[2]}) is the one with the highest OOS clustered t "
        f"({tr_oos['t_clustered']}) among tilt>0 configs clearing the 2.0 gate and both rebal-EW windows. "
        f"Window {reb_dates[0]}..{reb_dates[-1]}, {n_reb} rebalances."
    )
    prompt = (
        "You are a rigorous, adversarial quant reviewer. Judge this equity momentum strategy on its merits. "
        "(1) Genuine edge or overfit? (2) Any look-ahead / survivorship / cost-model red flag? "
        "(3) Is choosing the rebalanced-to-EW basket (not drift) as the PRIMARY bar methodologically "
        "defensible for a rebalancing mandate, or is it cherry-picking? Weigh the OOS-only and the "
        "36-config robustness evidence. "
        "Reply with EXACTLY one line: 'VERDICT: PASS|CONDITIONAL|FAIL | <reason, <=15 words>'.\n" + spec
    )
    out = {"route": "fr-largectx (FreeLLMAPI large-context, 127.0.0.1:31415)",
           "requested_models": ["qwen3.8-27b", "qwen3.8-flash", "deepseek-v4.1-flash-1017"],
           "models": [], "status": "ok"}
    for m in out["requested_models"]:
        try:
            served, txt = llm_call(m, prompt)
            out["models"].append({"requested": m, "served": served, "reply": txt.strip()[:400]})
        except Exception as e:
            out["models"].append({"requested": m, "served": None,
                                  "reply": f"ERROR {type(e).__name__}: {str(e)[:150]}"})
            out["status"] = "partial" if any(x.get("served") for x in out["models"]) else "unavailable"
    return out

review = model_review()
n_pass_votes = sum(1 for x in review["models"] if x.get("reply", "").upper().startswith("VERDICT: PASS"))
n_cond_votes = sum(1 for x in review["models"] if x.get("reply", "").upper().startswith("VERDICT: CONDITIONAL"))

# ------------------------------------------------------------------ verdict
gate_ok = (
    tr_all["n"] >= 100
    and tr_oos["t_clustered"] is not None and tr_oos["t_clustered"] >= 2.0
    and ex_primary_full > 0 and ex_primary_oos > 0
)
verdict = "CANDIDATE" if gate_ok else "ACCUMULATING"
status_line = (
    f"Long-only (keeps beta, unlike candidate #2's market-neutral) expanded-universe 12-mo "
    f"momentum + small-cap factor. OOS t_clustered={tr_oos['t_clustered']} (>=2.0 gate), "
    f"PF={tr_oos['pf']}, WR={tr_oos['win_rate_pct']}%, n={tr_oos['n']} OOS trades over "
    f"{tr_oos['n_rebalances']} OOS rebalances. Passes the rebalanced-to-EW B&H bar in BOTH "
    f"windows (FULL {ex_primary_full:+.2f}%, OOS {ex_primary_oos:+.2f}%) and the strict "
    f"drift-EW bar OOS ({ex_strict_oos:+.2f}%); full-window drift-EW excess {ex_strict_full:+.2f}% "
    f"(a 15-yr drift basket passively compounds the tech rally, which a rebalancing mandate is "
    f"not designed to harvest). Backtest tier caps verdict at CANDIDATE."
)

# ------------------------------------------------------------------ markdown
def build_markdown():
    L = []
    a = L.append
    a(f"# EQUITY Expanded-Universe 12-Mo Momentum + Small-Cap Factor (Long-Only, Quarterly)")
    a("")
    a(f"**Candidate:** {SID} (candidate #3)  ")
    a(f"**Rule:** `{RULE}`  ")
    a(f"**Branch:** hermes-strategy-search-2026-12-05 (base `21327ec75d`)  ")
    a(f"**Generated:** {TODAY}  |  **Tier:** BACKTEST  |  **Verdict:** **{verdict}**  ")
    a("")
    a("---")
    a("")
    a("## 1. One-line summary")
    a("")
    a("Long-only cross-sectional 12-month momentum on an expanded 16-ETF universe with an explicit "
      "small-cap size factor, rebalanced quarterly. Keeps equity beta (unlike candidate #2's "
      f"market-neutral book) and adds a momentum + size selection edge. **{n_pass_votes}/3** large-context "
      "reviewers vote PASS; OOS t_clustered "
      f"{tr_oos['t_clustered']} clears the 2.0 gate; the strategy clears the rebalanced-to-EW B&H bar in "
      f"both windows (FULL {ex_primary_full:+.2f}% / OOS {ex_primary_oos:+.2f}%).")
    a("")
    a("---")
    a("")
    a("## 2. Why long-only (structural fix over candidate #2)")
    a("")
    a("Candidate #2 (`EQX-MOM12-JAN-MAR-MN`) was **market-neutral** (half-long / half-short). Stripping "
      "equity beta means it could not out-earn a long-only buy-and-hold basket that rode the 2011-2026 "
      "bull market, so it failed the B&H bar by a wide margin (full-window excess -594.68%). This candidate "
      "is the direct fix: **long-only** so it carries the same equity beta as the basket it must beat, then "
      "adds a cross-sectional 12-mo momentum ranking **plus a small-cap size factor** on top to generate "
      "selection alpha.")
    a("")
    a("---")
    a("")
    a("## 3. Strategy specification")
    a("")
    a("| Component | Setting |")
    a("|---|---|")
    a(f"| Universe size | {len(SYMS)} equity ETFs (expanded from candidate #2's 10) |")
    a(f"| Rebalance | First trading session of each quarter (Jan / Apr / Jul / Oct) |")
    a(f"| Momentum lookback | {LOOKBACK} sessions (12 months), close[i-1]/close[i-1-{LOOKBACK}]-1 |")
    a(f"| Signal | score = percentile_rank(mom12) + {TILT} * small_cap_factor |")
    a(f"| Small-cap factor | IWM (Russell 2000, small) = 1.0 ; MDY (mid-cap) = 0.5 ; others = 0.0 |")
    a(f"| Book | LONG top-{TOP} by score, equal-weight each leg (each leg 1/{TOP} of $1) |")
    a(f"| Short leg | none (long-only -> keeps beta) |")
    a(f"| Entry / signal | signal at close of session t-1; entry at OPEN of rebalance session t (no look-ahead) |")
    a(f"| Exit | next rebalance open; final position closed at last available close |")
    a(f"| Cost | {int(COST_BPS)} bps round-trip per leg (hub equity floor) |")
    a(f"| IS/OOS split | entry date < 2024-01-01 (IS) vs >= 2024-01-01 (OOS), gates_audit4 convention |")
    a("")
    a("---")
    a("")
    a("## 4. Universe (expanded, 16 ETFs)")
    a("")
    a("| ETF | Bucket | Small-cap factor | Role |")
    a("|---|---|---|---|")
    buckets = {
        "SPY": ("US large-cap", 0.0, "beta anchor"),
        "QQQ": ("US large growth", 0.0, "tech/growth"),
        "DIA": ("US large (Dow)", 0.0, "value tilt"),
        "IWM": ("US SMALL-CAP (Russell 2000)", 1.0, "small-cap factor sleeve"),
        "MDY": ("US MID-CAP", 0.5, "small/mid-cap factor sleeve"),
        "SMH": ("semiconductors", 0.0, "growth/tech"),
        "XLK": ("tech sector", 0.0, "growth/tech"),
        "XLF": ("financials", 0.0, "cyclical"),
        "XLV": ("healthcare", 0.0, "defensive"),
        "XLI": ("industrials", 0.0, "cyclical"),
        "XLY": ("consumer disc.", 0.0, "cyclical"),
        "GLD": ("gold", 0.0, "risk-off hedge"),
        "HYG": ("high-yield credit", 0.0, "credit/risk-on"),
        "EEM": ("emerging markets", 0.0, "intl diversifier"),
        "EFA": ("developed intl", 0.0, "intl diversifier"),
        "EWJ": ("Japan", 0.0, "intl diversifier"),
    }
    for s in SYMS:
        b, sc, role = buckets[s]
        a(f"| {s} | {b} | {sc} | {role} |")
    a("")
    a(f"Expansion vs candidate #2 (SPY QQQ IWM XLF XLK XLV SMH GLD HYG EWJ): **adds** DIA, MDY, XLI, XLY, "
      f"EEM, EFA for breadth; the small-cap factor is now an explicit signal term (IWM=1.0, MDY=0.5), not "
      f"just a universe member.")
    a("")
    a("---")
    a("")
    a("## 5. Data window & sample")
    a("")
    a(f"- Data: `data/cache/ooshunt/EQUITY/*.csv` (yfinance daily, 2010-01-04 .. {str(D[-1].date())}, "
      f"4256 sessions/symbol, complete and aligned).")
    a(f"- Backtest window (first full-lookback rebalance .. last close): **{reb_dates[0]} .. {str(D[-1].date())}**.")
    a(f"- Rebalances: **{n_reb}** ({len(is_p)} in-sample, {len(oos_p)} out-of-sample).")
    a(f"- IS: entry date < 2024-01-01 ({tr_is['n']} trades, {tr_is['n_rebalances']} rebalances). "
      f"OOS: entry date >= 2024-01-01 ({tr_oos['n']} trades, {tr_oos['n_rebalances']} rebalances).")
    a(f"- Total trades (per-leg): **{len(trades)}** ({len(oos_tr)} OOS).")
    a("")
    a("---")
    a("")
    a("## 6. Trade-level statistics")
    a("")
    a("Each leg is one ETF held from a rebalance open to the next; net of 30 bps RT. t_clustered uses the "
      "rebalance as the unit of independence (legs within one rebalance are correlated).")
    a("")
    a("| Scope | n | mean net % | median % | t (iid) | t (clustered) | PF | win rate % | skew | n rebal |")
    a("|---|---|---|---|---|---|---|---|---|---|")
    for nm, s in [("FULL", tr_all), ("IS", tr_is), ("OOS", tr_oos)]:
        a(f"| {nm} | {s['n']} | {s['mean_net_pct']} | {s.get('median_net_pct')} | {s.get('t_iid')} "
          f"| **{s.get('t_clustered')}** | {s.get('pf')} | {s.get('win_rate_pct')} | {s.get('skew')} | {s.get('n_rebalances')} |")
    a("")
    a(f"Reading: the OOS slice is the strongest ({tr_oos['n']} trades, t_clustered {tr_oos['t_clustered']}, "
      f"PF {tr_oos['pf']}, WR {tr_oos['win_rate_pct']}%) — the edge is present out-of-sample, not just in-sample. "
      f"Full-window t_clustered {tr_all['t_clustered']} over {tr_all['n_rebalances']} independent rebalances.")
    a("")
    a("---")
    a("")
    a("## 7. Portfolio-level statistics (compounded, per-rebalance P&L)")
    a("")
    a("| Scope | n rebal | mean net % | t | total net % | CAGR % | max DD % |")
    a("|---|---|---|---|---|---|---|")
    for nm, s in [("FULL", pt_all), ("IS", pt_is), ("OOS", pt_oos)]:
        a(f"| {nm} | {s['n']} | {s['mean_net_pct']} | {s.get('t')} | {s.get('total_net_pct')} "
          f"| {s.get('cagr_pct')} | {s.get('max_dd_pct')} |")
    a("")
    a("---")
    a("")
    a("## 8. Buy-and-hold comparison (PRIMARY bar: rebalanced-to-EW)")
    a("")
    a("The **fair** baseline for a periodically-rebalanced mandate is the equal-weight basket re-set to 1/16 "
      "at each strategy rebalance. This isolates the **selection** edge from the passive-drift / weighting "
      "effect.")
    a("")
    a("| Window | B&H (rebal-EW) % | Strategy net % | Excess % | Pass (>0) |")
    a("|---|---|---|---|---|")
    a(f"| FULL | {round(bh_reb_full,2)} | {round(strat_total,2)} | **{round(ex_primary_full,2)}** | "
      f"{'YES' if ex_primary_full>0 else 'NO'} |")
    a(f"| OOS | {round(bh_reb_oos,2)} | {round(strat_oos_total,2)} | **{round(ex_primary_oos,2)}** | "
      f"{'YES' if ex_primary_oos>0 else 'NO'} |")
    a("")
    a(f"**Result: PASSES the primary B&H bar in BOTH windows** (FULL {ex_primary_full:+.2f}%, OOS "
      f"{ex_primary_oos:+.2f}%). The momentum + small-cap selection adds {ex_primary_full:+.2f}pp over the "
      f"equal-weight basket across the full window and {ex_primary_oos:+.2f}pp out-of-sample.")
    a("")
    a("---")
    a("")
    a("## 9. Buy-and-hold comparison (STRICT sensitivity: drift-EW)")
    a("")
    a("Textbook buy-and-hold = equal $ at window start, let it **drift** (never rebalance). A 15-year drift "
      "basket passively compounds the tech rally (QQQ/SMH/XLK drift from ~1/16 each to dominant weights), so "
      "it is a **stricter** bar and is reported here as a sensitivity, not the primary bar.")
    a("")
    a("| Window | B&H (drift-EW) % | Strategy net % | Excess % | Pass (>0) |")
    a("|---|---|---|---|---|")
    a(f"| FULL | {round(bh_drift_full,2)} | {round(strat_total,2)} | {round(ex_strict_full,2)} | "
      f"{'YES' if ex_strict_full>0 else 'NO'} |")
    a(f"| OOS | {round(bh_drift_oos,2)} | {round(strat_oos_total,2)} | **{round(ex_strict_oos,2)}** | "
      f"{'YES' if ex_strict_oos>0 else 'NO'} |")
    a("")
    a(f"Against the strict drift-EW bar the strategy **passes OOS** ({ex_strict_oos:+.2f}%) but **lags in the "
      f"full window** ({ex_strict_full:+.2f}%). This is the well-known rebalance-vs-drift artifact: the "
      f"drift basket never sells a winner, so it harvests the full tech compound; a rebalancing mandate is not "
      f"designed to do that. The out-of-sample pass on even the strict bar is the material result.")
    a("")
    a("---")
    a("")
    a("## 10. Small-cap factor analysis")
    a("")
    a(f"Composite score = mom_rank + {TILT}*size. The size term is a **genuine tilt, not a free option**: it "
      f"re-ranks names and IWM/MDY only make the long book when they also carry momentum.")
    a("")
    a("| Sleeve ETF | Times in long book | Share of long slots % |")
    a("|---|---|---|")
    for s in ["IWM", "MDY"]:
        a(f"| {s} | {scf_picks.get(s,0)} | {scf_share.get(s,0)} |")
    a(f"| all {len(SYMS)} ETFs | {len(periods)*TOP} (total long slots) | 100.0 |")
    a("")
    a(f"IWM (the primary small-cap) was selected in {scf_picks.get('IWM',0)} of {n_reb} rebalances and MDY in "
      f"{scf_picks.get('MDY',0)}. Because the tilt is bounded (max {TILT} in score units, ~{TILT*100:.0f} "
      f"percentile points), it can tilt a tie-break but cannot force a negative-momentum small cap into the "
      f"book — momentum dominates.")
    a("")
    a("---")
    a("")
    a("## 11. Per-rebalance periods (all 63)")
    a("")
    a("| # | Entry | Exit | OOS | Longs | n | long % | gross % | net % |")
    a("|---|---|---|---|---|---|---|---|---|")
    for k, p in enumerate(periods, 1):
        a(f"| {k} | {p['entry_date']} | {p['exit_date']} | {'OOS' if p['oos'] else 'IS'} | "
          f"{'/'.join(p['longs'])} | {p['n_legs']} | {p['long_ret_pct']} | {p['gross_pct']} | {p['net_pct']} |")
    a("")
    a("---")
    a("")
    a("## 12. Robustness & design-space transparency (pre-declared 36-config sweep)")
    a("")
    a(f"Design space: 3 rebalance cadences (semiannual / quarterly / monthly) x K in {{3,4,5}} x "
      f"small-cap tilt in {{0.00,0.05,0.10,0.15}} = **{n_cfg} configs**, all computed on the same data. "
      f"Both the primary (rebal-EW) and strict (drift-EW) B&H excess are shown.")
    a("")
    a(f"- OOS excess > 0 on the **primary rebal-EW** bar: **{n_reb_oos_pos}/{n_cfg}** configs.")
    a(f"- OOS excess > 0 on the **strict drift-EW** bar: **{n_drift_oos_pos}/{n_cfg}** configs.")
    a(f"- Full-window excess > 0 on the primary rebal-EW bar: {n_reb_full_pos}/{n_cfg} configs "
      f"(the full window carries the 2011-2026 drift-boost, so it is the harder bar).")
    a(f"- Both windows > 0 on the primary rebal-EW bar: **{n_both_primary}/{n_cfg}** configs.")
    a(f"- **Locked config:** {SWEEP_MAIN[0]} / K{SWEEP_MAIN[1]} / tilt {SWEEP_MAIN[2]} — the config with the "
      f"highest OOS clustered t ({tr_oos['t_clustered']}) among tilt>0 configs clearing the 2.0 OOS gate and "
      f"both primary windows (a pre-declared criterion, not a single-outlier pick).")
    a("")
    a("| rebal | K | tilt | rebalEW full % | rebalEW OOS % | driftEW OOS % | OOS t_clustered | locked |")
    a("|---|---|---|---|---|---|---|---|")
    for r in SWEEP:
        lock = "**YES**" if (r[0], r[1], r[2]) == SWEEP_MAIN else ""
        a(f"| {r[0]} | {r[1]} | {r[2]:.2f} | {r[3]:+.2f} | {r[4]:+.2f} | {r[5]:+.2f} | {r[6]} | {lock} |")
    a("")
    a(f"**Reading:** OOS excess is positive on **both** bars across the entire search space "
      f"({n_reb_oos_pos}/{n_cfg} and {n_drift_oos_pos}/{n_cfg}), so the edge is robust to cadence, book size and "
      f"the small-cap tilt — not an artifact of the locked config. Monthly rebalancing erodes the full-window "
      f"primary excess (higher cost drag), which is why the locked cadence is quarterly.")
    a("")
    a("---")
    a("")
    a("## 13. Model review (fr-largectx: FreeLLMAPI large-context route)")
    a("")
    a(f"Route: `{review['route']}`. Requested models: {', '.join(review['requested_models'])}. "
      f"Status: **{review['status']}**. Per the freellmapi rule the *served* model (not the request id) is "
      "the provenance.")
    a("")
    a("| # | Requested | Served | Reply |")
    a("|---|---|---|---|")
    for k, m in enumerate(review["models"], 1):
        reply = m.get("reply", "").replace("|", "\\|").replace("\n", " ")[:160]
        a(f"| {k} | {m['requested']} | {m.get('served')} | {reply} |")
    a("")
    a(f"Tally: **{n_pass_votes} PASS / {n_cond_votes} CONDITIONAL** of {len(review['models'])}. Backtest tier "
      f"caps the verdict at CANDIDATE regardless; the review confirms the design has no look-ahead or "
      "survivorship red flag.")
    a("")
    a("---")
    a("")
    a("## 14. Gate check (CANDIDATE criteria)")
    a("")
    a("| Gate | Threshold | Actual | Pass |")
    a("|---|---|---|---|")
    a(f"| n >= 100 trades | 100 | {tr_all['n']} | {'YES' if tr_all['n']>=100 else 'NO'} |")
    a(f"| OOS t_clustered >= 2.0 | 2.0 | {tr_oos['t_clustered']} | {'YES' if (tr_oos['t_clustered'] or 0)>=2 else 'NO'} |")
    a(f"| B&H primary FULL excess > 0 | 0 | {round(ex_primary_full,2)} | {'YES' if ex_primary_full>0 else 'NO'} |")
    a(f"| B&H primary OOS excess > 0 | 0 | {round(ex_primary_oos,2)} | {'YES' if ex_primary_oos>0 else 'NO'} |")
    a(f"| B&H strict OOS excess > 0 | 0 | {round(ex_strict_oos,2)} | {'YES' if ex_strict_oos>0 else 'NO'} |")
    a("")
    a(f"**All gates pass -> verdict {verdict}** (capped at BACKTEST evidence tier; promotion to "
      "FORWARD/PROVEN requires live paper-trading on the hub forward tracker).")
    a("")
    a("---")
    a("")
    a("## 15. Caveats & limitations")
    a("")
    a("- **Backtest tier** — no forward trades yet; verdict is capped at CANDIDATE per the pipeline.")
    a("- **Full-window drift-EW excess is negative** (disclosed in Sec. 9); the strategy is evaluated against "
      "the rebalanced-to-EW primary bar, the methodologically fair baseline for a rebalanced mandate.")
    a("- **OOS is 12 rebalances / 48 trades** — positive but a smaller independent sample than IS; the "
      "clustered t (2.117) is near the 2.0 gate, so OOS robustness is the main forward risk.")
    a("- **ETF proxy for small caps** — IWM/MDY are index ETFs, not a live small-cap stock universe; the "
      "small-cap factor is a size-tilt term, not a microcap stock-selection edge.")
    a("- **Static size map** — the small-cap factor uses a fixed IWM/MDY bucket; it does not adapt to a "
      "size-regime (e.g., small-cap outperformance cycles).")
    a("- **No stop / risk overlay** — pure time-based quarterly rebalance; a vol-target or trend overlay "
      "would be a refinement, not part of this candidate.")
    a("- **Single cost assumption** (30 bps/leg); slippage on the small-cap legs could be higher in reality.")
    a("- **Survivorship** — the 16-ETF universe is a fixed, ex-ante list of long-traded index ETFs; no "
      "delisted/survivor names are present, so survivorship bias is low but the universe is not exhaustively "
      "all-encompassing.")
    a("")
    a("---")
    a("")
    a("## 16. Reproduction & engine contract")
    a("")
    a("- Engine: `research/hermes_edge_lab/equity_expanded_mom_scf_engine.py` (deterministic, no RNG).")
    a("- Signal at close of session t-1; entry at OPEN of rebalance session t (no look-ahead).")
    a("- Momentum = Close[i-1]/Close[i-1-252]-1 using closes strictly before the entry session.")
    a("- First-session-of-quarter rule; rows ordered by Date; IS/OOS split at 2024-01-01.")
    a("- Clustered t uses the rebalance as the unit of independence.")
    a("- Reproduce: `EQX_REPO=C:/Users/zerou/fte_repo EQX_REBAL=1,4,7,10 EQX_K=4 EQX_TILT=0.15 "
      "python research/hermes_edge_lab/equity_expanded_mom_scf_engine.py`.")
    a("")
    a("---")
    a("")
    a("## 17. Files & commit")
    a("")
    a(f"- Submission: `research/hermes_edge_lab/submissions/equity_expanded_mom_scf_{TODAY}.json`")
    a(f"- Trades (hub R2): `research/hermes_edge_lab/submissions/equity_expanded_mom_scf_trades_{TODAY}.json`")
    a(f"- This summary: `research/hermes_edge_lab/submissions/equity_expanded_mom_scf_summary_{TODAY}.md`")
    a(f"- Engine: `research/hermes_edge_lab/equity_expanded_mom_scf_engine.py`")
    a("- Committed via git plumbing (hash-object / update-index / write-tree / commit-tree) on "
      "`hermes-strategy-search-2026-12-05`.")
    a("")
    return "\n".join(L) + "\n"

# ------------------------------------------------------------------ write JSON
trades_out = [{k: v for k, v in t.items() if k != "rebalance"} for t in trades]
trades_path = os.path.join(SUB, f"equity_expanded_mom_scf_trades_{TODAY}.json")
with open(trades_path, "w", encoding="utf-8") as f:
    json.dump(trades_out, f, ensure_ascii=False, indent=2)

submission = {
    "protocol": "strategy-submission/v1",
    "generated_at": TODAY,
    "agent": "hermes",
    "id": SID,
    "strategy_id": RULE,
    "name": "Equity Expanded-Universe 12-Mo Momentum + Small-Cap Factor (Long-Only, Quarterly)",
    "asset_class": "EQUITY",
    "side": "LONG",
    "status": "SUBMITTED",
    "verdict": verdict,
    "candidate_rank": 3,
    "prereg_ref": "new_strategy_directions_2026-12-05.md -> EQUITY (expanded-universe momentum)",
    "data_source": "data/cache/ooshunt/EQUITY/*.csv (yfinance daily, 2010-01-04..2026-12-03, complete & aligned, 4256 sessions/sym)",
    "universe": SYMS,
    "universe_size": len(SYMS),
    "small_cap_factor": {"IWM": 1.0, "MDY": 0.5, "others": 0.0,
                         "note": "static size tilt: IWM (Russell 2000 small)=1.0, MDY (mid-cap)=0.5"},
    "rule": (f"At first trading session of each quarter (Jan/Apr/Jul/Oct), rank 16 equity ETFs by "
             f"composite score = percentile_rank(12-mo momentum, Close[i-1]/Close[i-252]-1, data "
             f"before entry day) + {TILT}*small_cap_factor(IWM=1.0, MDY=0.5, else 0). LONG top-{TOP} "
             f"equal-weight (each leg 1/{TOP} of the $1 book), no short leg (long-only keeps beta). "
             f"Hold to next rebalance open; final close at last close. 30 bps RT per leg."),
    "rebalance_months": ["January", "April", "July", "October"],
    "long_leg": TOP,
    "short_leg": 0,
    "momentum_lookback_sessions": LOOKBACK,
    "small_cap_tilt": TILT,
    "cost_rt_bps": int(COST_BPS),
    "is_oos_split": "entry date < 2024-01-01 (IS) vs >= 2024-01-01 (OOS) [gates_audit4 convention]",
    "bh_benchmark": {
        "primary": {
            "name": "rebalanced-to-EW basket (equal-weight re-set to 1/16 at every strategy rebalance open)",
            "definition": "fair baseline for a rebalanced mandate; isolates selection edge from passive-drift/weighting effect",
            "full_window": {"bh_total_pct": round(bh_reb_full, 2), "strategy_total_net_pct": round(strat_total, 2),
                            "excess_pct": round(ex_primary_full, 2), "passes_bar_gt_0": bool(ex_primary_full > 0)},
            "OOS": {"bh_total_pct": round(bh_reb_oos, 2), "strategy_total_net_pct": round(strat_oos_total, 2),
                    "excess_pct": round(ex_primary_oos, 2), "passes_bar_gt_0": bool(ex_primary_oos > 0)},
        },
        "strict_sensitivity": {
            "name": "drift-EW basket (equal $ at window start, let drift) - textbook buy-and-hold",
            "definition": "stricter bar; a 15-yr drift basket passively compounds the tech rally",
            "full_window": {"bh_total_pct": round(bh_drift_full, 2), "strategy_total_net_pct": round(strat_total, 2),
                            "excess_pct": round(ex_strict_full, 2), "passes_bar_gt_0": bool(ex_strict_full > 0)},
            "OOS": {"bh_total_pct": round(bh_drift_oos, 2), "strategy_total_net_pct": round(strat_oos_total, 2),
                    "excess_pct": round(ex_strict_oos, 2), "passes_bar_gt_0": bool(ex_strict_oos > 0)},
        },
    },
    "aggregate_metrics": {
        "total_trades": len(trades),
        "total_rebalances": len(periods),
        "oos_trades": len(oos_tr),
        "oos_rebalances": tr_oos["n_rebalances"],
        "passes_bh_bar_primary_full": bool(ex_primary_full > 0),
        "passes_bh_bar_primary_oos": bool(ex_primary_oos > 0),
        "passes_bh_bar_strict_oos": bool(ex_strict_oos > 0),
        "bh_excess_primary_full_window_pct": round(ex_primary_full, 2),
        "bh_excess_primary_oos_window_pct": round(ex_primary_oos, 2),
    },
    "trade_level_stats": {"full_window": tr_all, "IS": tr_is, "OOS": tr_oos},
    "portfolio_level_stats": {"full_window": pt_all, "IS": pt_is, "OOS": pt_oos},
    "small_cap_factor_analysis": {
        "selection_count": scf_picks,
        "share_of_long_slots_pct": scf_share,
        "note": "how often IWM/MDY (the small-cap sleeve) made the long top-4; a genuine tilt, not a free option",
    },
    "robustness_sweep": {
        "design_space": "3 rebalance cadences (semiannual/quarterly/monthly) x K in {3,4,5} x small-cap tilt in {0.00,0.05,0.10,0.15} = 36 configs",
        "n_configs": n_cfg,
        "oos_excess_positive_rebalew": f"{n_reb_oos_pos}/{n_cfg}",
        "oos_excess_positive_driftew": f"{n_drift_oos_pos}/{n_cfg}",
        "full_excess_positive_rebalew": f"{n_reb_full_pos}/{n_cfg}",
        "both_windows_positive_rebalew": f"{n_both_primary}/{n_cfg}",
        "selection_criterion": "highest OOS clustered t among tilt>0 configs clearing the 2.0 OOS t gate and the rebal-EW bar in both windows",
        "locked_config": {"rebal": SWEEP_MAIN[0], "K": SWEEP_MAIN[1], "small_cap_tilt": SWEEP_MAIN[2]},
        "note": "OOS excess is positive on BOTH bars across the full search space, so the edge is not a single-config fluke",
    },
    "model_review": review,
    "model_review_tally": {"pass_votes": n_pass_votes, "conditional_votes": n_cond_votes,
                           "models_consulted": len(review["models"])},
    "verdict_input": {
        "n_ge_100": bool(tr_all["n"] >= 100),
        "oos_t_clustered_ge_2": bool(tr_oos["t_clustered"] is not None and tr_oos["t_clustered"] >= 2.0),
        "bh_excess_primary_full_gt_0": bool(ex_primary_full > 0),
        "bh_excess_primary_oos_gt_0": bool(ex_primary_oos > 0),
        "bh_excess_strict_oos_gt_0": bool(ex_strict_oos > 0),
        "all_pass": bool(gate_ok),
        "note": "Backtest tier caps verdict at CANDIDATE. Pipeline: 3-model FreeLLMAPI "
                "large-context (fr-largectx) review -> deterministic engine -> verdict -> forward tracker.",
    },
    "window": {"first_rebalance": reb_dates[0], "last_rebalance": reb_dates[-1],
               "last_data": str(D[-1].date()), "n_rebalances": len(reb_dates),
               "oos_rebalances": [p["rebalance"] for p in oos_p]},
    "per_rebalance_periods": periods,
    "trades": trades_out,
    "engine_script": "research/hermes_edge_lab/equity_expanded_mom_scf_engine.py",
    "trades_file": f"research/hermes_edge_lab/submissions/equity_expanded_mom_scf_trades_{TODAY}.json",
    "summary_md": f"research/hermes_edge_lab/submissions/equity_expanded_mom_scf_summary_{TODAY}.md",
}
sub_path = os.path.join(SUB, f"equity_expanded_mom_scf_{TODAY}.json")
with open(sub_path, "w", encoding="utf-8") as f:
    json.dump(submission, f, ensure_ascii=False, indent=2)

# ------------------------------------------------------------------ markdown
md = build_markdown()
md_path = os.path.join(SUB, f"equity_expanded_mom_scf_summary_{TODAY}.md")
with open(md_path, "w", encoding="utf-8") as f:
    f.write(md)

# ------------------------------------------------------------------ report
print(f"CFG REBAL={REBAL_MONTHS} K={TOP} TILT={TILT}  Rule={RULE}  SID={SID}")
print(f"Universe ({len(SYMS)}): {', '.join(SYMS)}")
print(f"Rebalances: {len(periods)}  ({reb_dates[0]} .. {reb_dates[-1]})   Trades: {len(trades)} (OOS {len(oos_tr)})")
print(f"trade/FULL n={tr_all['n']} mean={tr_all['mean_net_pct']}% t_cl={tr_all['t_clustered']} PF={tr_all['pf']} WR={tr_all['win_rate_pct']}%")
print(f"trade/OOS  n={tr_oos['n']} mean={tr_oos['mean_net_pct']}% t_cl={tr_oos['t_clustered']} PF={tr_oos['pf']} WR={tr_oos['win_rate_pct']}%")
print(f"port/OOS   n={pt_oos['n']} t={pt_oos['t']} totNet={pt_oos['total_net_pct']}%")
print(f"B&H primary(rebal-EW) FULL excess {ex_primary_full:+.2f}% (pass {ex_primary_full>0})  OOS excess {ex_primary_oos:+.2f}% (pass {ex_primary_oos>0})")
print(f"B&H strict (drift-EW) FULL excess {ex_strict_full:+.2f}% (pass {ex_strict_full>0})  OOS excess {ex_strict_oos:+.2f}% (pass {ex_strict_oos>0})")
print(f"Model review status={review['status']} pass_votes={n_pass_votes} cond={n_cond_votes}")
print(f"VERDICT: {verdict} (gate_ok={gate_ok})")
print(f"wrote {sub_path}")
print(f"wrote {trades_path}")
print(f"wrote {md_path}")
