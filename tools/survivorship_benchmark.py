#!/usr/bin/env python3
"""Is "ML equity beats SPY" edge, or universe selection?

The peer study (2026-12-02) compared a long-only, equal-weighted book of 20 large
caps against SPY and reported 19.5% CAGR vs 15.6%. That comparison is asymmetric:
SPY is a cap-weighted index of ~500 names, while the book is 20 names chosen
*because they are large in 2026*. Measuring 2016-2026 performance on a universe
selected in 2026 is survivorship selection, and it flatters any long-only strategy
run on those names.

This script separates the two effects:

  1. Universe premium — equal-weight buy-and-hold of the SAME 20 names vs SPY over
     the same window. Any gap here is selection, not skill.
  2. Model effect — the ML book vs equal-weight buy-and-hold of the same 20 names
     over the model's own out-of-sample window, paired name-by-name, net of costs.

If (1) is large, the peer's headline is mostly (1). If (2) is ~0, the model adds
nothing on top of holding the basket.

It also reports the corrected AUC (probability-based, not hard-label) per name and
the number of *independent* bets — 20 overlapping names at a 20-day horizon is far
fewer than n OOS rows.

Usage:
  python3 tools/survivorship_benchmark.py --horizon 20 --model rf
  python3 tools/survivorship_benchmark.py --limit 3 --horizon 5   # quick check
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

TOOLS = Path(__file__).resolve().parent
REPO = TOOLS.parent
sys.path.insert(0, str(TOOLS))

from ml_stock_backtest import build_features, fetch_data, run_backtest  # noqa: E402

# 20 current large caps — deliberately the kind of "large in 2026" list the peer's
# study used. That is the bias being measured, so we reproduce it on purpose.
UNIVERSE = [
    "AAPL", "MSFT", "NVDA", "AMZN", "GOOGL", "META", "TSLA", "AVGO", "JPM", "V",
    "UNH", "XOM", "JNJ", "WMT", "PG", "MA", "HD", "CVX", "LLY", "KO",
]

# Point-in-time control: the 20 largest S&P 500 issuers as they stood on
# 2016-05-09, from the archived slickcharts S&P 500-by-weight page of that date:
# https://web.archive.org/web/20160509232433/http://slickcharts.com/sp500
# Top 20 distinct issuers by index weight; GOOG dropped as a duplicate share
# class of GOOGL. FB is included under its current ticker META (same legal
# issuer, renamed 2022-06-09). This list contains none of NVDA/AVGO/LLY/MA/V/
# UNH — the names that did the work in the 2026-selected basket.
PIT2016 = [
    "AAPL", "MSFT", "XOM", "JNJ", "GE", "META", "BRK-B", "AMZN", "T", "WFC",
    "JPM", "PG", "GOOGL", "VZ", "PFE", "CVX", "KO", "HD", "DIS", "PM",
]
PIT2016_ASOF = "2016-05-09"


def model_factory(name):
    if name == "rf":
        from sklearn.ensemble import RandomForestClassifier
        return lambda: RandomForestClassifier(n_estimators=200, max_depth=6,
                                              min_samples_leaf=20, random_state=0, n_jobs=-1)
    if name == "lr":
        from sklearn.linear_model import LogisticRegression
        return lambda: LogisticRegression(max_iter=2000, C=0.1, random_state=0)
    raise ValueError(name)


def curve_stats(rets, ppy=252):
    r = np.asarray([x for x in rets if np.isfinite(x)], dtype=float)
    if len(r) < 2:
        return {"cagr": None, "sharpe": None, "mdd": None, "vol": None, "n": int(len(r))}
    cum = np.cumprod(1.0 + r)
    years = len(r) / ppy
    cagr = cum[-1] ** (1.0 / years) - 1.0 if cum[-1] > 0 else -1.0
    vol = float(np.std(r, ddof=1) * math.sqrt(ppy))
    sharpe = float(np.mean(r) * ppy / (vol + 1e-12))
    peak = np.maximum.accumulate(cum)
    mdd = float(((cum - peak) / peak).min())
    return {"cagr": float(cagr), "sharpe": sharpe, "mdd": mdd, "vol": vol, "n": int(len(r))}


def daily_series(df, y_pred, dates, cost_bps):
    """Replicates simulate_returns but keeps the daily series so several names can
    be combined into an equal-weight book on a shared calendar."""
    logret = np.log(df["Close"] / df["Close"].shift(1))
    fwd = logret.shift(-1)
    idx = df.index
    dts = pd.DatetimeIndex(dates)
    f = np.array([fwd.loc[d] if d in idx else np.nan for d in dts], dtype=float)
    pred = np.asarray(y_pred)
    pos = np.where(pred == 1, 1.0, 0.0)
    chg = np.abs(np.diff(np.concatenate([[0.0], pos])))
    strat = pos * f - chg * cost_bps / 1e4
    return pd.Series(strat, index=dts), pd.Series(f, index=dts)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="rf", choices=["rf", "lr"])
    ap.add_argument("--horizon", type=int, default=20)
    ap.add_argument("--train-len", type=int, default=750)
    ap.add_argument("--test-len", type=int, default=125)
    ap.add_argument("--start", default="2016-01-01")
    ap.add_argument("--end", default="2026-11-30")
    ap.add_argument("--cost-bps", type=float, default=10.0)
    ap.add_argument("--limit", type=int, default=0, help="only first N names (quick check)")
    ap.add_argument("--universe", default="current", choices=["current", "pit2016"],
                    help="current = large caps chosen in 2026; pit2016 = top 20 by weight on 2016-05-09")
    ap.add_argument("--no-model", action="store_true",
                    help="universe premium only — skip model fitting")
    ap.add_argument("--out", default="reports/survivorship_benchmark.json")
    args = ap.parse_args()

    base = PIT2016 if args.universe == "pit2016" else UNIVERSE
    tickers = base[: args.limit] if args.limit else base
    closes, per_name, strat_cols, bh_cols = {}, [], {}, {}

    for t in tickers:
        try:
            df = fetch_data(t, args.start, args.end)
        except Exception as e:  # noqa: BLE001
            print(f"  ! {t}: fetch failed {type(e).__name__}: {str(e)[:80]}")
            continue
        closes[t] = df["Close"]
        if args.no_model:
            print(f"  {t:6s} close-only, {len(df)} bars", flush=True)
            continue
        feat = build_features(df, horizon=args.horizon)
        res = run_backtest(feat, model_factory(args.model),
                           train_len=args.train_len, test_len=args.test_len,
                           horizon=args.horizon)
        strat, bh = daily_series(feat, res["y_pred"], res["dates"], args.cost_bps)
        strat_cols[t], bh_cols[t] = strat, bh
        st_tot = float(np.prod(1 + strat) - 1)
        bh_tot = float(np.prod(1 + bh) - 1)
        per_name.append({
            "ticker": t, "n_oos": res["n_oos"], "accuracy": round(res["accuracy"], 4),
            "majority": round(res["majority_class_rate"], 4),
            "auc_proba": (round(res["roc_auc"], 4) if res["roc_auc"] is not None else None),
            "strat_total": round(st_tot, 4), "bh_total": round(bh_tot, 4),
            "diff": round(st_tot - bh_tot, 4),
            "first": str(strat.index[0].date()), "last": str(strat.index[-1].date()),
        })
        print(f"  {t:6s} n={res['n_oos']:4d} acc={res['accuracy']:.3f} "
              f"auc={res['roc_auc'] if res['roc_auc'] is None else round(res['roc_auc'], 3)} "
              f"model={st_tot:+.1%} hold={bh_tot:+.1%} diff={st_tot - bh_tot:+.1%}", flush=True)

    # Guard on closes, not per_name: --no-model skips the model loop entirely and
    # would otherwise exit before the universe premium is computed.
    if not closes:
        print("no names produced results")
        return 2

    # ---- 1. Universe premium: EW buy-and-hold of these names vs SPY, full window
    px = pd.DataFrame(closes).dropna(how="all")
    r = px.pct_change().dropna(how="all")
    ew = r.mean(axis=1)  # equal weight, daily rebalanced
    spy = fetch_data("SPY", args.start, args.end)["Close"]
    spy_r = spy.pct_change().dropna()
    common = ew.index.intersection(spy_r.index)
    ew_m, spy_m = curve_stats(ew.loc[common]), curve_stats(spy_r.loc[common])

    # ---- 2. Model effect: EW of the model's own daily returns vs EW buy-and-hold,
    #         on the calendar all names share (paired, same dates, same costs).
    S = pd.DataFrame(strat_cols).dropna()
    B = pd.DataFrame(bh_cols).dropna()
    common_idx = S.index.intersection(B.index)
    S, B = S.loc[common_idx], B.loc[common_idx]
    ew_model = curve_stats(S.mean(axis=1))
    ew_hold = curve_stats(B.mean(axis=1))

    diffs = np.array([p["diff"] for p in per_name], dtype=float)
    mean_d = float(diffs.mean()) if len(diffs) else 0.0
    sd_d = float(diffs.std(ddof=1)) if len(diffs) > 1 else 0.0
    t_paired = mean_d / (sd_d / math.sqrt(len(diffs))) if sd_d else 0.0
    aucs = [p["auc_proba"] for p in per_name if p["auc_proba"] is not None]
    bets = int(round(len(common_idx) / max(args.horizon, 1)))

    print("\n=== 1. UNIVERSE PREMIUM (same names, equal-weight, vs cap-weighted SPY) ===")
    print(f"  window          {common_index_range(common)}")
    print(f"  EW 20 names     CAGR {fmt_pct(ew_m['cagr'])}  Sharpe {fmt_num(ew_m['sharpe'])}  MDD {fmt_pct(ew_m['mdd'])}")
    print(f"  SPY             CAGR {fmt_pct(spy_m['cagr'])}  Sharpe {fmt_num(spy_m['sharpe'])}  MDD {fmt_pct(spy_m['mdd'])}")
    print(f"  selection gap   CAGR {fmt_pct((ew_m['cagr'] or 0) - (spy_m['cagr'] or 0))} "
          f"-> that much of any 'beats SPY' claim needs no model at all")

    print("\n=== 2. MODEL EFFECT (vs the correct control, same names, same dates) ===")
    if args.no_model:
        print("  skipped (--no-model)")
    print(f"  shared window   {common_index_range(common_idx)}")
    print(f"  EW ML book      CAGR {fmt_pct(ew_model['cagr'])}  Sharpe {fmt_num(ew_model['sharpe'])}  MDD {fmt_pct(ew_model['mdd'])}")
    print(f"  EW buy & hold   CAGR {fmt_pct(ew_hold['cagr'])}  Sharpe {fmt_num(ew_hold['sharpe'])}  MDD {fmt_pct(ew_hold['mdd'])}")
    print(f"  model minus hold CAGR {fmt_pct((ew_model['cagr'] or 0) - (ew_hold['cagr'] or 0))}")
    print(f"  per-name paired diff mean {mean_d:+.2%} sd {sd_d:.2%} t {t_paired:+.2f} (n_ names={len(diffs)})")
    print(f"  independent bets ~{bets} (= {len(common_idx)} OOS days / {args.horizon}d horizon), "
          f"not {sum(p['n_oos'] for p in per_name)} rows")
    if aucs:
        print(f"  proba AUC       mean {np.mean(aucs):.4f}  min {min(aucs):.4f}  max {max(aucs):.4f}  "
              f">0.52: {sum(1 for a in aucs if a > 0.52)}/{len(aucs)}")

    verdict = []
    if ew_m["cagr"] is not None and spy_m["cagr"] is not None and ew_m["cagr"] - spy_m["cagr"] > 0.02:
        verdict.append("universe selection alone accounts for most of the 'beats SPY' gap")
    if abs(t_paired) < 2:
        verdict.append(f"model does not beat holding the same basket (paired t={t_paired:+.2f})")
    if aucs and np.mean(aucs) < 0.52:
        verdict.append(f"ranking power below the 0.52 gate on probabilities (mean AUC {np.mean(aucs):.3f})")
    print("\nVERDICT: " + ("; ".join(verdict) if verdict else "mixed — inspect per-name table"))

    out = {
        "config": vars(args),
        "universe": tickers,
        "universe_kind": args.universe,
        "universe_source": ("slickcharts S&P 500 by weight, archived " + PIT2016_ASOF
                            if args.universe == "pit2016" else "large caps chosen 2026 (hindsight)"),
        "universe_premium": {"ew": ew_m, "spy": spy_m,
                             "gap_cagr": (ew_m["cagr"] or 0) - (spy_m["cagr"] or 0),
                             "window": common_index_range(common)},
        "model_effect": {"ew_model": ew_model, "ew_hold": ew_hold,
                         "gap_cagr": (ew_model["cagr"] or 0) - (ew_hold["cagr"] or 0),
                         "per_name_diff_mean": mean_d, "per_name_diff_sd": sd_d,
                         "paired_t": t_paired, "independent_bets_est": bets,
                         "auc_mean": float(np.mean(aucs)) if aucs else None,
                         "auc_n_above_052": sum(1 for a in aucs if a > 0.52) if aucs else 0,
                         "window": common_index_range(common_idx)},
        "per_name": per_name,
        "verdict": verdict,
    }
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(out, indent=2))
    print(f"\nwrote {args.out}")
    return 0


def common_index_range(idx):
    return f"{idx[0].date()} .. {idx[-1].date()}" if len(idx) else "n/a"


def fmt_pct(x):
    return "n/a" if x is None else f"{x:+.2%}"


def fmt_num(x):
    return "n/a" if x is None else f"{x:+.2f}"


if __name__ == "__main__":
    sys.exit(main())
