#!/usr/bin/env python3
"""Are the trend cells that survived the gate one factor, or several edges?

The 2026-12-01T0956Z asset-class sweep left 12 cells blocked *only* by the
deflated-Sharpe gate. Nine of them are EQUITY trend/momentum, one is the same
construction on ETFs. Before treating them as separate candidates, measure how
much of their return variation is a single common factor:

  * correlation of the cells' daily net returns,
  * variance share of the first principal component,
  * each cell's beta / R^2 on an equal-weight trend factor and the Sharpe of the
    residual,
  * and the factor's own Sharpe.

A cell whose Sharpe collapses to ~0 once the factor is removed is not an
independent edge -- it is exposure to trend, which the whole group shares.

Rebuilt from the exact sweep code path (the module's own primitives), by
capturing the net return series the sweep already computes.

Usage:
  python3 tools/equity_trend_factor_test.py \
      --sweep reports/ASSET_CLASS_HYPOTHESIS_SWEEP_2026-12-01T0956Z.json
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

import asset_class_hypothesis_sweep as sweep  # noqa: E402


def fails_only_dsr(cell, gate):
    """Same gate arithmetic the sweep uses, read off its own stored fields."""
    if cell["active_days"] < gate["min_active_days"]:
        return False
    if (cell.get("oos_mean_bps") or 0.0) <= gate["oos_mean_bps_gt"]:
        return False
    lb = cell.get("ci_lb_bps")
    if lb is None or lb <= gate["oos_boot_lb_bps_gt"]:
        return False
    p = cell.get("p_value")
    if p is None or p > gate["oos_pvalue_le"]:
        return False
    if (cell.get("oos_mdd") or 0.0) < gate["oos_mdd_p95_ge"]:
        return False
    ret = cell.get("sharpe_retention")
    if ret is None or ret < gate["sharpe_retention_ge"]:
        return False
    return (cell.get("dsr") or 0.0) < gate["dsr_ge"]


def ann_sharpe(x: pd.Series) -> float:
    x = pd.Series(x).dropna()
    if len(x) < 30:
        return float("nan")
    sd = float(x.std(ddof=1))
    return float(x.mean() / sd * math.sqrt(252.0)) if sd > 0 else float("nan")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sweep", default="reports/ASSET_CLASS_HYPOTHESIS_SWEEP_2026-12-01T0956Z.json")
    ap.add_argument("--out", default="reports/equity_trend_factor_test.json")
    ap.add_argument("--effective-trials", default="160,40,10,5,1",
                    help="trial counts for the DSR sensitivity (the sweep used 160)")
    args = ap.parse_args()

    rep = json.loads(Path(args.sweep).read_text())
    gate, cells = rep["gate"], rep["cells"]
    targets = [c for c in cells if fails_only_dsr(c, gate)]
    print(f"{len(targets)} cells are blocked only by DSR:")
    for c in sorted(targets, key=lambda x: -x["oos_sharpe"]):
        print(f"  {c['asset_class']:9s} {c['id']:4s} {c['name'][:34]:34s} "
              f"oos_sr={c['oos_sharpe']:+.3f} dsr={c['dsr']:.3f}")
    if len(targets) < 2:
        print("fewer than 2 cells -- nothing to correlate")
        return 2

    # Capture the net series the sweep's own evaluate() receives, without
    # duplicating any strategy construction.
    captured: dict[str, pd.Series] = {}
    orig_eval = sweep.evaluate

    def capture(cls, hid, name, net, exposure, bench_ret, cost_bps):
        captured[f"{cls}/{hid}"] = pd.Series(net).astype(float)
        return orig_eval(cls, hid, name, net, exposure, bench_ret, cost_bps)

    sweep.evaluate = capture  # type: ignore[assignment]

    wanted = {(c["asset_class"], c["id"]) for c in targets}
    by_class: dict[str, list] = {}
    for (cls, hid) in sorted(wanted):
        for h in sweep.HYPOTHESES[cls]:
            if h[0] == hid:
                by_class.setdefault(cls, []).append(h)

    info = {f"{c['asset_class']}/{c['id']}": c for c in targets}
    for cls, hyps in by_class.items():
        closes_d, bench = sweep.load_class(cls)
        if len(closes_d) < 2:
            print(f"  ! {cls}: only {len(closes_d)} series cached")
            continue
        closes = pd.DataFrame(closes_d).sort_index()
        bench_ret = bench.pct_change(fill_method=None) if bench is not None else None
        for hid, name, family, params in hyps:
            if sweep.run_hypothesis(cls, hid, name, family, params, closes, bench_ret) is None:
                print(f"  ! {cls}/{hid}: unbuildable now")

    sweep.evaluate = orig_eval  # type: ignore[assignment]

    series = {k: v for k, v in captured.items() if k in info}
    print(f"\n{len(series)} of {len(targets)} series rebuilt")
    if len(series) < 2:
        print("not enough rebuilt series")
        return 2

    px = pd.DataFrame(series).dropna(how="all")
    n_common = int(px.dropna().shape[0])
    print(f"common dates with all cells present: {n_common} of {len(px)} rows")
    px = px.dropna()
    if len(px) < 250:
        print("fewer than 250 common rows -- too thin to correlate")
        return 2

    corr = px.corr()
    print("\npairwise daily-return correlation:")
    cols = list(px.columns)
    print("            " + " ".join(f"{c.split('/')[-1]:>7s}" for c in cols))
    for a in cols:
        print(f"  {a.split('/')[-1]:>8s}  " + " ".join(f"{corr.loc[a, b]:7.2f}" for b in cols))
    off = corr.where(~np.eye(len(corr), dtype=bool))
    print(f"\n  min {np.nanmin(off.to_numpy()):.3f}  median {np.nanmedian(off.to_numpy()):.3f}  "
          f"max {np.nanmax(off.to_numpy()):.3f}")

    # first principal component of standardised returns
    z = (px - px.mean()) / px.std(ddof=1)
    vals, vecs = np.linalg.eigh(np.corrcoef(z.to_numpy().T))
    order = np.argsort(vals)[::-1]
    vals = vals[order]
    evr = vals / vals.sum()
    load = np.abs(vecs[:, order[0]])
    print(f"\nfirst PC explains {evr[0]:.1%} of variance "
          f"(second {evr[1]:.1%}, eigen spectrum {np.round(vals, 2).tolist()})")
    print("  largest loadings: " + ", ".join(
        f"{cols[i].split('/')[-1]}={load[i]:.2f}" for i in np.argsort(load)[::-1][:5]))

    factor = px.mean(axis=1)
    f_sr = ann_sharpe(factor)
    print(f"\nequal-weight trend factor Sharpe {f_sr:+.3f}; windows "
          f"{px.index[0].date()} .. {px.index[-1].date()}")
    print("\ncell vs factor:")
    print(f"  {'cell':>10s} {'class':>10s} {'Sharpe':>8s} {'beta':>7s} {'R2':>6s} "
          f"{'resid SR':>9s} {'SR share':>9s} {'alpha t':>8s}")
    rows = []
    for c in cols:
        y = px[c].to_numpy()
        x = factor.to_numpy()
        beta = float(np.cov(y, x)[0, 1] / np.var(x, ddof=1))
        resid = pd.Series(y - beta * x, index=px.index)
        r2 = float(np.corrcoef(y, x)[0, 1] ** 2)
        sr, rsr = ann_sharpe(px[c]), ann_sharpe(resid)
        share = (sr ** 2 - rsr ** 2) / sr ** 2 if sr and np.isfinite(sr) and sr != 0 else float("nan")
        alpha_t = float(resid.mean() / resid.std(ddof=1) * math.sqrt(len(resid))) if resid.std(ddof=1) else 0.0
        cell = info[c]
        print(f"  {c.split('/')[-1]:>10s} {cell['asset_class']:>10s} {sr:+8.2f} {beta:7.3f} "
              f"{r2:6.2f} {rsr:+9.2f} {share:+9.1%} {alpha_t:+8.2f}")
        rows.append({"cell": c, "asset_class": cell["asset_class"], "name": cell["name"],
                     "sweep_oos_sharpe": cell["oos_sharpe"], "sharpe_common_window": sr,
                     "factor_beta": beta, "r2": r2, "residual_sharpe": rsr,
                     "sharpe_share_from_factor": share, "residual_alpha_t": alpha_t})

    # ---- DSR sensitivity: 160 trials assume independence, but 81% of this
    # group's variance is one factor. Recompute the deflated Sharpe at smaller
    # effective trial counts, using both the sweep's cross-trial variance and the
    # (much smaller) variance among these 12 correlated cells.
    mult = rep["multiplicity"]
    var_sweep = float(mult["var_sr_daily"])
    # The sweep's stored DSR is computed on the OOS segment (p2) only -- use the
    # same segment, otherwise the recomputation is not comparable to it.
    p2_slice = {c: px[c][px.index >= sweep.P2_START] for c in cols}
    cell_sr = np.array([sweep.sharpe(p2_slice[c].to_numpy()) for c in cols])
    var_local = float(np.var(cell_sr, ddof=1))
    print(f"\nDSR sensitivity (daily SR variance: sweep {var_sweep:.6f}, "
          f"these 12 cells {var_local:.6f})")
    print(f"  {'n_eff':>5s} {'sr0 ann':>8s} {'max DSR':>8s} {'passers':>8s}  (var = sweep)")
    best_stored = max(info[c]["dsr"] for c in info)
    sens = []
    for n_eff in [int(x) for x in args.effective_trials.split(",")]:
        row = {"n_eff": n_eff, "var_sweep": {}, "var_local": {}}
        for tag, var in (("var_sweep", var_sweep), ("var_local", var_local)):
            sr0 = sweep.expected_max_sr(n_eff, var)
            dsrs = {c: float(sweep.dsr(p2_slice[c].to_numpy(), sr0)) for c in cols}
            row[tag] = {"sr0_ann": sr0 * math.sqrt(252.0),
                        "max_dsr": max(dsrs.values()),
                        "n_pass": sum(1 for d in dsrs.values() if d >= 0.95),
                        "per_cell": dsrs}
        sens.append(row)
        print(f"  {n_eff:5d} {row['var_sweep']['sr0_ann']:8.3f} "
              f"{row['var_sweep']['max_dsr']:8.3f} {row['var_sweep']['n_pass']:8d}"
              f"   (local var: max {row['var_local']['max_dsr']:.3f}, "
              f"{row['var_local']['n_pass']} pass, sr0 {row['var_local']['sr0_ann']:.2f})")
    n_true = int(mult["n_trials"])
    n_true_row = next((r["var_sweep"]["max_dsr"] for r in sens if r["n_eff"] == n_true), None)
    print(f"  stored best DSR in the sweep report: {best_stored:.3f} "
          f"(recomputed at n={n_true}: "
          f"{'not in --effective-trials' if n_true_row is None else f'{n_true_row:.3f}'})")

    explained = [r["sharpe_share_from_factor"] for r in rows if np.isfinite(r["sharpe_share_from_factor"])]
    verdict = []
    if evr[0] > 0.4:
        verdict.append(f"one factor explains {evr[0]:.0%} of return variance")
    if explained and float(np.median(explained)) > 0.5:
        verdict.append(f"median cell gets {np.median(explained):.0%} of its squared Sharpe "
                       f"from the shared factor")
    if sum(1 for r in rows if np.isfinite(r["residual_alpha_t"]) and abs(r["residual_alpha_t"]) > 2) == 0:
        verdict.append("no cell retains a significant residual alpha after removing the factor")
    if explained and float(np.median(explained)) > 0.5:
        verdict.append("the 160-trial DSR penalty overcounts this group: effective independent "
                       "trials here are ~1, so the multiplicity bar should be recomputed, not 160")
    print("\nVERDICT: " + ("; ".join(verdict) if verdict else "cells are not a single factor"))

    out = {
        "sweep_report": args.sweep,
        "cells": [c["asset_class"] + "/" + c["id"] for c in targets],
        "common_dates": int(len(px)),
        "window": f"{px.index[0].date()} .. {px.index[-1].date()}",
        "correlation": corr.round(4).to_dict(),
        "pc1_variance_share": float(evr[0]),
        "pc1_loadings": {cols[i]: float(load[i]) for i in range(len(cols))},
        "factor_sharpe": f_sr,
        "per_cell": rows,
        "dsr_sensitivity": sens,
        "correlation_median": float(np.nanmedian(off.to_numpy())),
        "verdict": verdict,
    }
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(out, indent=2))
    print(f"\nwrote {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
