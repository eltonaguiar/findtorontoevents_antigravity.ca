#!/usr/bin/env python3
"""PBO estimator impact audit — does the known PBO defect change any verdict?

Read-only.  Opens no market data of its own beyond the screen's existing cache,
produces no picks, promotes nothing.

WHY THIS EXISTS
---------------
`tools/variant_screen_20x8.py` computes PBO with `pbo_class()`, which returns
`1.0 - mean(ranks)` over hand-made splits.  The correct CSCV quantity is
`fraction of splits where the in-sample winner ranks in the bottom half
out-of-sample`.  These are different estimators, and the screen's is biased
upward: it reports the *average degradation* of rank, not the *probability of
out-of-sample underperformance*.  That is why every cell in a class carries an
identical PBO (the value is computed once per class and copied onto every row).

For STK-19 I measured screen 0.1875 vs corrected 0.0035 -- a 50x overstatement.
For MF-19 I measured 0.3125 vs 0.078.  So the defect is real and large.

The open question this script closes: **does correcting it change any verdict in
the 152-cell registry?**  A verdict can only change if a cell is one gate short
AND pbo is one of its failures.  This script finds those cells and, for each
class that has one, recomputes the corrected CSCV PBO on the exact same matrix
the screen used.

A cell that flips here is a CANDIDATE, not a PASS, and CANDIDATE means "worth
forward-testing" -- never "profitable" and never "sized".  No capital is
authorized by this script or by its output.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import sys
from pathlib import Path

import pandas as pd

GATES = ["oos_mean", "ci_lb", "ci_lb_2x", "both_halves", "dsr", "pbo", "excess"]


def _load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=None,
                    help="repo root (default: two levels above this file)")
    ap.add_argument("--screen", default="tools/variant_screen_20x8.py")
    ap.add_argument("--registry",
                    default="reports/variant_screen_2026-12-01.json")
    ap.add_argument("--out", default=None)
    args = ap.parse_args()

    ROOT = Path(args.root).resolve() if args.root else Path(__file__).resolve().parents[1]
    screen_path = ROOT / args.screen
    reg_path = ROOT / args.registry

    if not screen_path.exists():
        print(f"BLOCKED: gate module absent: {screen_path}\n"
              "Verdicts are not reproducible without it. Refusing to emit a number.")
        return 5
    if not reg_path.exists():
        print(f"BLOCKED: registry snapshot absent: {reg_path}")
        return 5

    sha = hashlib.sha256(screen_path.read_bytes()).hexdigest()
    screen = _load_module("variant_screen", screen_path)

    aud_path = ROOT / "tools" / "audit_variant_screen_gates.py"
    if not aud_path.exists():
        print(f"BLOCKED: corrected-CSCV module absent: {aud_path}")
        return 5
    aud = _load_module("gate_audit", aud_path)

    reg = json.loads(reg_path.read_text())
    rows = reg["rows"]

    # ---- 1. which cells are one corrected-PBO away from a different label? ----
    at_risk: dict[str, list[dict]] = {}
    for r in rows:
        g = r.get("gate_flags") or {}
        if not g:
            continue
        n = sum(1 for k in GATES if g.get(k))
        fails = [k for k in GATES if not g.get(k)]
        if "pbo" not in fails:
            continue
        if n == 5:          # corrected pbo -> 6/7 -> CANDIDATE
            at_risk.setdefault(r["asset_class"], []).append(
                {"id": r["id"], "gates": n, "fails": fails, "would_become": "CANDIDATE",
                 "dsr": r.get("dsr"), "screen_pbo": r.get("pbo")})
        elif n == 6:        # corrected pbo -> 7/7 -> PASS
            at_risk.setdefault(r["asset_class"], []).append(
                {"id": r["id"], "gates": n, "fails": fails, "would_become": "PASS",
                 "dsr": r.get("dsr"), "screen_pbo": r.get("pbo")})

    print("=" * 78)
    print("PBO ESTIMATOR IMPACT AUDIT")
    print("=" * 78)
    print(f"gate module sha256: {sha}")
    print(f"registry: {reg.get('generated_at', '?')}  rows: {len(rows)}")
    print()
    print("cells where `pbo` is a failure AND the cell is one gate short:")
    if not at_risk:
        print("  (none) — correcting PBO cannot change any verdict in this registry.")
    for cls, items in at_risk.items():
        print(f"  {cls}:")
        for it in items:
            print(f"    {it['id']:<8} {it['gates']}/7 fails={','.join(it['fails'])}"
                  f"  -> {it['would_become']}  (dsr={it['dsr']:.4f},"
                  f" screen pbo={it['screen_pbo']:.4f})")

    # ---- 2. recompute both estimators on the screen's own class matrices -----
    # Exact replication of the screen's per-class loop, so the two PBO numbers
    # are computed on the identical return matrix.  Carry variants return None
    # from positions() and are excluded, same as in the screen.
    print()
    print("recomputing both estimators on the screen's own class matrices:")
    print(f"  {'class':<16}{'cells':>6}{'screen pbo':>12}{'corrected':>11}"
          f"{'verdict?':>10}")
    class_result = {}
    for cls, (universe, bench_sym, cost_bps) in screen.CLASSES.items():
        px = screen.aligned(universe)
        if px is None:
            continue
        ret = px.pct_change(fill_method=None)
        mats = {}
        for i, (fam, look, hold, side) in enumerate(screen.VARIANTS, 1):
            w = screen.positions(px, fam, look, hold, side)
            if w is None:
                continue
            w = w.reindex(px.index).fillna(0.0)
            if float(w.abs().sum().sum()) == 0:
                continue
            gross = (w.shift(1) * ret).sum(axis=1)
            turnover = w.diff().abs().sum(axis=1)
            mats[f"{screen.CLASS_CODE[cls]}-{i:02d}"] = (
                gross - turnover * cost_bps / 1e4).dropna()
        if not mats:
            continue
        mat = pd.concat(mats.values(), axis=1)

        p_screen = screen.pbo_class(mat)
        try:
            p_proper = aud.cscv_pbo_proper(mat)
            if isinstance(p_proper, tuple):
                p_proper = p_proper[0]
        except Exception as e:  # noqa: BLE001
            print(f"  {cls:<16} corrected CSCV failed: {type(e).__name__}: {e}")
            p_proper = None

        cls_at_risk = at_risk.get(cls, [])
        if cls_at_risk and p_proper is not None:
            verdict = ("FLIPS -> " + "/".join(sorted({i['would_become'] for i in cls_at_risk}))
                       if p_proper < 0.05 else "no flip (still fails 0.05)")
        elif cls_at_risk:
            verdict = "UNKNOWN"
        else:
            verdict = "-"
        print(f"  {cls:<16}{len(mats):>6}{p_screen:>12.4f}"
              f"{(p_proper if p_proper is not None else float('nan')):>11.4f}"
              f"  {verdict}")
        class_result[cls] = {"cells": len(mats), "screen_pbo": p_screen,
                             "corrected_cscv": p_proper,
                             "at_risk": [i["id"] for i in cls_at_risk]}

    # ---- 3. bottom line -----------------------------------------------------
    print()
    flips = []
    for cls, items in at_risk.items():
        cr = class_result.get(cls) or {}
        pc = cr.get("corrected_cscv")
        if pc is not None and pc < 0.05:
            flips.extend(items)
    print(f"BOTTOM LINE: {len(flips)} of {len(rows)} registry cells change label "
          f"under a corrected PBO.")
    for f_ in flips:
        print(f"  {f_['id']}  KILL -> {f_['would_become']}  (dsr {f_['dsr']:.4f} still fails)")
    if flips:
        print()
        print("  These are CANDIDATES, not PASSes: each still fails the DSR gate.")
        print("  CANDIDATE means worth forward-testing. No capital, no promotion.")
    print()
    print("NOTE: PBO is computed once per class and copied onto every row, so a")
    print("      corrected PBO moves a class atomically, not cell by cell.")

    if args.out:
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps({
            "gate_sha256": sha,
            "registry": args.registry,
            "n_rows": len(rows),
            "at_risk_by_class": at_risk,
            "class_estimators": class_result,
            "flips": flips,
        }, indent=2))
        print(f"\nwrote {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
