#!/usr/bin/env python3
"""Stress the one matrix cell that passed: non-overlapping eval, permutation null,
economics after cost, and parameter sensitivity.

The matrix gate was passed by 1 cell out of 512. With 512 draws, a max AUC of ~3.1 SD is
what pure noise produces (expected max of 512 nulls is ~3.5 SD), and the 16h labels
overlap 4:1 inside each test block. Both problems are handled here:

  1. stride     — score only every h-th test bar, so no label window overlaps another
  2. permutation— 200 label permutations through the identical pipeline -> null AUC
  3. economics  — net bps per trade at 5/10 bp round trip, vs always-long and buy&hold
  4. sensitivity— does the AUC survive depth/iteration changes (a knife-edge is noise)

Run: /usr/bin/python3 tools/research/validate_winner.py --symbol ETHUSDT --bar 1h --horizon 4
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import roc_auc_score

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(REPO_ROOT / "tools/research"))
import predictability_matrix as pm  # noqa: E402

BLOCKS = [(0.55, 0.70), (0.70, 0.85), (0.85, 1.00)]
COST_BPS = {"CRYPTO": 10.0, "STOCKS": 5.0, "ETF": 5.0, "FOREX": 4.0, "FUTURES": 8.0}


def mk(depth=3, iters=60):
    return HistGradientBoostingClassifier(
        max_iter=iters, max_depth=depth, learning_rate=0.08,
        min_samples_leaf=40, random_state=pm.SEED)


def prepare(symbol: str, bar: str, h: int):
    if bar == "1h":
        df = pm.read_ohlcv(pm.INTRA / f"{symbol}_1h.csv")
        cls = pm.classify(f"{symbol}_1h.csv", "intraday")
        if h == 4:
            df = pm.resample_4h(df)
    else:
        df = None
        for kind in ("stock", "etf", "panel"):
            f = {"stock": pm.STOCK, "etf": pm.ETF, "panel": pm.PANEL}[kind] / f"{symbol}_1d.csv"
            if f.exists():
                df = pm.read_ohlcv(f)
                cls = pm.classify(f.name, kind)
                break
    X = pm.features(df)
    fwd = np.log(df["close"].shift(-h) / df["close"])
    y = (fwd > 0).astype(float)
    y[fwd.isna()] = np.nan
    d = X.copy()
    d["y"] = y
    d["fwd"] = fwd
    d = d.dropna()
    return df, d, cls


def folds_arrays(d, h, stride: int | None):
    n = len(d)
    Xv = d.drop(columns=["y", "fwd"]).to_numpy(float)
    yv = d["y"].to_numpy(float)
    fv = d["fwd"].to_numpy(float)
    out = []
    for lo, hi in BLOCKS:
        te0, te1 = int(n * lo), int(n * hi)
        tr_end = te0 - h
        if tr_end < 200 or te1 - te0 < 60:
            continue
        idx = np.arange(te0, te1)
        if stride:
            idx = idx[::stride]
        out.append((max(0, tr_end - pm.MAX_TRAIN), tr_end, idx))
    return Xv, yv, fv, out


def evaluate(Xv, yv, fv, spec, depth=3, iters=60):
    P, T, R = [], [], []
    for tr0, tr1, idx in spec:
        m = mk(depth, iters).fit(Xv[tr0:tr1], yv[tr0:tr1])
        P.append(m.predict_proba(Xv[idx])[:, 1])
        T.append(yv[idx])
        R.append(fv[idx])
    return np.concatenate(P), np.concatenate(T), np.concatenate(R)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--symbol", required=True)
    ap.add_argument("--bar", default="1h", choices=["1h", "1d"])
    ap.add_argument("--horizon", type=int, default=4)
    ap.add_argument("--perms", type=int, default=200)
    a = ap.parse_args()

    df, d, cls = prepare(a.symbol, a.bar, a.horizon)
    stride = a.horizon if a.bar == "1h" else a.horizon
    Xv, yv, fv, spec_all = folds_arrays(d, a.horizon, None)
    Xv2, yv2, fv2, spec_ns = folds_arrays(d, a.horizon, stride)
    if not spec_all or not spec_ns:
        raise SystemExit("not enough data for folds")

    P_o, T_o, R_o = evaluate(Xv, yv, fv, spec_all)
    P_n, T_n, R_n = evaluate(Xv2, yv2, fv2, spec_ns)
    auc_o = float(roc_auc_score(T_o, P_o))
    auc_n = float(roc_auc_score(T_n, P_n))
    acc_n = float(((P_n > 0.5) == (T_n > 0.5)).mean())
    base_n = float(T_n.mean())

    # permutation null on the non-overlapping evaluation
    rng = np.random.default_rng(pm.SEED)
    null_aucs = []
    for _ in range(a.perms):
        Pn, Tn = [], []
        for tr0, tr1, idx in spec_ns:
            ysh = rng.permutation(yv2[tr0:tr1])
            m = mk().fit(Xv2[tr0:tr1], ysh)
            Pn.append(m.predict_proba(Xv2[idx])[:, 1])
            Tn.append(yv2[idx])
        null_aucs.append(float(roc_auc_score(np.concatenate(Tn), np.concatenate(Pn))))
    null_aucs = np.array(null_aucs)
    p_perm = float((null_aucs >= auc_n).mean())

    # economics on non-overlapping rows
    cost = COST_BPS.get(cls, 10.0) / 1e4
    econ = {}
    for thr in (0.50, 0.55, 0.60, 0.65):
        for side in ("long", "long_short"):
            sel = np.ones(len(P_n), bool)
            direction = np.where(P_n >= 0.5, 1.0, -1.0)
            if side == "long":
                sel = P_n >= thr
                net = direction[sel] * R_n[sel] - cost
            else:
                conf = np.abs(P_n - 0.5) >= (thr - 0.5)
                sel = conf
                net = direction[sel] * R_n[sel] - cost
            if sel.sum() < 30:
                continue
            econ[f"{side}_p{thr:.2f}"] = {
                "n_trades": int(sel.sum()),
                "net_bps_per_trade": round(float(net.mean()) * 1e4, 2),
                "hit_rate": round(float((net > 0).mean()), 4),
                "t": round(float(net.mean() / (net.std(ddof=1) / np.sqrt(len(net)))), 3),
                "sum_net_pct": round(float(net.sum()) * 100, 2),
            }
    always_long = float((R_n - cost).mean()) * 1e4
    # buy & hold of the same window: first to last close
    bh = float(df["close"].iloc[-1] / df["close"].iloc[int(len(df) * 0.55)] - 1.0) * 100

    # sensitivity
    sens = {}
    for depth, iters in ((2, 60), (3, 30), (3, 120), (4, 60)):
        Ps, Ts, _ = evaluate(Xv2, yv2, fv2, spec_ns, depth, iters)
        sens[f"depth{depth}_iter{iters}"] = round(float(roc_auc_score(Ts, Ps)), 4)

    # DSR-style bar for the family: 512 trials
    n_trials = 512
    z = (auc_n - 0.5) / (auc_n * (1 - auc_n) / min(T_n.sum(), len(T_n) - T_n.sum())) ** 0.5
    p_single = float(0.5 * (1 - np.math.erf(abs(z) / np.sqrt(2)))) if hasattr(np, "math") else None
    try:
        from math import erf, sqrt
        p_single = float(0.5 * (1 - erf(abs(z) / sqrt(2))))
    except Exception:
        pass
    p_bonferroni = None if p_single is None else min(1.0, p_single * n_trials)

    out = {
        "task": "VALIDATE_WINNER", "symbol": a.symbol, "bar": a.bar,
        "horizon_bars": a.horizon, "asset_class": cls,
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "overlapping": {"n": int(len(T_o)), "auc": round(auc_o, 4)},
        "non_overlapping": {"n": int(len(T_n)), "auc": round(auc_n, 4),
                            "acc": round(acc_n, 4), "base_rate": round(base_n, 4),
                            "majority_acc": round(max(base_n, 1 - base_n), 4),
                            "stride_bars": stride},
        "permutation_null": {"reps": a.perms, "mean": round(float(null_aucs.mean()), 4),
                             "sd": round(float(null_aucs.std(ddof=1)), 4),
                             "p95": round(float(np.percentile(null_aucs, 95)), 4),
                             "max": round(float(null_aucs.max()), 4),
                             "p_value": p_perm},
        "economics": econ,
        "always_long_net_bps": round(always_long, 2),
        "buy_hold_pct_same_window": round(bh, 2),
        "sensitivity_auc": sens,
        "multiplicity": {"n_trials_family": n_trials, "z": round(float(z), 3),
                         "p_single": p_single, "p_bonferroni": p_bonferroni},
    }
    path = REPO_ROOT / f"research/VALIDATE_{a.symbol}_{a.bar}_h{a.horizon}_2026-11-30.json"
    path.write_text(json.dumps(out, indent=2, default=str))
    print(json.dumps({k: v for k, v in out.items() if k != "economics"}, indent=1, default=str))
    print("\neconomics:")
    for k, v in econ.items():
        print(f"  {k}: n={v['n_trades']} net={v['net_bps_per_trade']:+.2f}bp "
              f"hit={v['hit_rate']:.3f} t={v['t']:+.2f} sum={v['sum_net_pct']:+.2f}%")
    return 0


if __name__ == "__main__":
    sys.exit(main())
