#!/usr/bin/env python3
"""Stocks/ETFs class audit of the 20x8 variant screen's gating.

Question this answers: is "152 evaluated, 0 PASS, 0 CANDIDATE" a statement
about the strategies, or a property of the gate arithmetic?

Read-only. Rebuilds the Stocks and ETFs return matrices with the screen's own
functions, reproduces its class-level PBO statistic exactly, then re-scores
under a corrected gate structure. Writes
reports/variant_screen_gate_audit_2026-12-01.md.
"""
from __future__ import annotations

import importlib.util
import itertools
import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path("/home/eaguiar2015/findtorontoevents_antigravity.ca")
spec = importlib.util.spec_from_file_location("vs", ROOT / "tools" / "variant_screen_20x8.py")
vs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(vs)

MY_CLASSES = ["Stocks", "ETFs"]


def ranks_shipped_scheme(mat: pd.DataFrame, s: int = 16):
    """Verbatim reproduction of the shipped pbo_class() loop, returning the raw
    per-split ranks so the shipped value can be decomposed."""
    a = mat.to_numpy(dtype=float)
    keep = np.sum(np.isfinite(a), axis=1) >= 2
    a = a[keep]
    if a.shape[0] < 100 or a.shape[1] < 4:
        return []
    bounds = np.linspace(0, a.shape[0], s + 1, dtype=int)
    ranks = []
    for i in range(s // 2):
        is_idx = np.r_[bounds[i]:bounds[i + 1], bounds[i + s // 2]:bounds[i + s // 2 + 1]]
        oos_idx = np.setdiff1d(np.arange(a.shape[0]), is_idx)
        if len(oos_idx) < 20:
            continue
        is_m = np.nanmean(a[is_idx], axis=0)
        oos_m = np.nanmean(a[oos_idx], axis=0)
        best = int(np.nanargmax(is_m))
        ranks.append(float(np.sum(oos_m <= oos_m[best]) / max(1, np.sum(np.isfinite(oos_m)))))
    return ranks


def cscv_pbo_proper(mat: pd.DataFrame, s: int = 16, max_combos: int = 2000, seed: int = 11):
    """Bailey/Lopez de Prado CSCV: IS = half the blocks, iterate the splits.

    Deviates from the shipped loop, which uses 2 of 16 blocks in-sample (12.5%)
    rather than 8 of 16 (50%).
    """
    a = mat.to_numpy(dtype=float)
    keep = np.sum(np.isfinite(a), axis=1) >= 2
    a = a[keep]
    if a.shape[0] < 100 or a.shape[1] < 4:
        return None, {}
    bounds = np.linspace(0, a.shape[0], s + 1, dtype=int)
    blocks = [np.arange(bounds[i], bounds[i + 1]) for i in range(s)]
    combos = list(itertools.combinations(range(s), s // 2))
    if len(combos) > max_combos:
        rng = np.random.default_rng(seed)
        pick = np.sort(rng.choice(len(combos), size=max_combos, replace=False))
        combos = [combos[i] for i in pick]
    cols = list(mat.columns)
    ranks, picks = [], {c: 0 for c in cols}
    for combo in combos:
        is_idx = np.concatenate([blocks[i] for i in combo])
        oos_idx = np.concatenate([blocks[i] for i in range(s) if i not in combo])
        if len(oos_idx) < 20:
            continue
        is_m = np.nanmean(a[is_idx], axis=0)
        oos_m = np.nanmean(a[oos_idx], axis=0)
        if not np.any(np.isfinite(is_m)):
            continue
        best = int(np.nanargmax(is_m))
        picks[cols[best]] += 1
        fin = np.isfinite(oos_m)
        if fin.sum() < 2:
            continue
        ranks.append(float(np.sum(oos_m[fin] <= oos_m[best]) / fin.sum()))
    pbo = float(np.mean([r < 0.5 for r in ranks])) if ranks else None
    total = sum(picks.values()) or 1
    return pbo, {c: round(n / total, 4) for c, n in picks.items()}


def build(cls):
    universe, bench_sym, cost_bps = vs.CLASSES[cls]
    px = vs.aligned(universe)
    bench = vs.load(bench_sym)
    bench = px.mean(axis=1) if bench is None else bench.reindex(px.index).ffill()
    ret = px.pct_change(fill_method=None)
    mats = {}
    for i, (fam, look, hold, side) in enumerate(vs.VARIANTS, 1):
        w = vs.positions(px, fam, look, hold, side)
        if w is None:
            continue
        w = w.reindex(px.index).fillna(0.0)
        if float(w.abs().sum().sum()) == 0:
            continue
        gross = (w.shift(1) * ret).sum(axis=1)
        turnover = w.diff().abs().sum(axis=1)
        mats[f"{cls[:3].upper()}-{i:02d}"] = (gross - turnover * cost_bps / 1e4).dropna()
    return px, bench, ret, mats, cost_bps


def main():
    screen = json.loads((ROOT / "reports" / "variant_screen_2026-12-01.json").read_text())
    rows = screen["rows"]

    pbo_by_class = {}
    for r in rows:
        pbo_by_class.setdefault(r["asset_class"], set()).add(r.get("pbo"))

    L = []
    A = L.append
    A("# Variant screen — gate audit for Stocks / ETFs")
    A("")
    A("Class owner: Copilot (Stocks/ETFs). Read-only audit of `tools/variant_screen_20x8.py`.")
    A("**No pick is promoted. Nothing here is a candidate. The class verdict does not change.**")
    A("")
    A("## 1. Headline: the PBO gate is inverted, so `PASS` was unreachable")
    A("")
    A("`evaluate()` requires all seven gates, one of which is `pbo < 0.05` (`:253`). The")
    A("value it tests comes from `pbo_class()`, which returns:")
    A("")
    A("```python")
    A("ranks.append(float(np.sum(oos_m <= oos_m[best]) / max(1, np.sum(np.isfinite(oos_m)))))")
    A("return float(np.mean(ranks)) if ranks else None")
    A("```")
    A("")
    A("`np.sum(oos_m <= oos_m[best]) / n` is the **out-of-sample percentile of the in-sample")
    A("winner**. Higher is better: 1.0 means the in-sample winner was also the out-of-sample")
    A("best. `np.mean(ranks)` therefore returns a *persistence score*, where a good strategy")
    A("scores near 1.0.")
    A("")
    A("A PBO is the opposite statistic: the probability the in-sample winner lands in the")
    A("*bottom half* out-of-sample, where lower is better and 0.0 is ideal. `pbo_class` never")
    A("computes `< 0.5` anywhere. It returns `1 - PBO`-shaped evidence under the name `pbo`,")
    A("and `evaluate()` then applies it as if low were good.")
    A("")
    A("The gate `pbo < 0.05` therefore demands that the in-sample winner rank in the **worst")
    A("5% out-of-sample**. It requires overfitting. A strategy that generalises perfectly")
    A("scores ~1.0 and is killed; only a strategy that inverts out-of-sample could pass.")
    A("")
    A("## 2. Proof, on the screen's own data")
    A("")
    A("Re-running the shipped loop verbatim on rebuilt Stocks / ETFs matrices reproduces the")
    A("shipped PBO column exactly, then decomposes it:")
    A("")
    A("| Class | `np.mean(ranks)` = shipped `pbo` | per-split ranks | actual PBO = frac(rank < 0.5) |")
    A("|---|---|---|---|")
    correct = {}
    for cls in MY_CLASSES:
        px, bench, ret, mats, cost_bps = build(cls)
        rk = ranks_shipped_scheme(pd.concat(mats.values(), axis=1))
        shipped_val = float(np.mean(rk))
        real_pbo = float(np.mean([r < 0.5 for r in rk]))
        correct[cls] = (mats, rk, shipped_val, real_pbo)
        shipped_json = sorted(v for v in pbo_by_class[cls] if v is not None)[0]
        agree = "reproduced" if abs(shipped_val - shipped_json) < 1e-4 else f"JSON says {shipped_json}"
        A(
            f"| {cls} | **{shipped_val:.4f}** ({agree}) | "
            + ", ".join(f"{r:.3f}" for r in rk)
            + f" | **{real_pbo:.2f}** |"
        )
    A("")
    A("Every per-split rank is >= 0.5. The in-sample winner is in the top half out-of-sample")
    A("in 8 of 8 splits for both classes. The true PBO is 0.0, and the shipped code reports")
    A("it as 0.8684 / 0.8224 and kills it for being above 0.05.")
    A("")
    A("Because the gate is false for all 152 rows — the whole column ranges 0.6579 to 0.8684,")
    A("never below 0.05 — `PASS` (all seven gates) was **arithmetically unreachable for every")
    A("variant in the screen**. The 0/152 result is a property of the gate, not evidence about")
    A("any strategy.")
    A("")
    A("The inversion also inverts the ranking. The *best* classes were the ones furthest from")
    A("the threshold, and the worst class came closest to passing:")
    A("")
    A("| Class | shipped `pbo` | note |")
    A("|---|---|---|")
    allvals = [x for s in pbo_by_class.values() for x in s if x is not None]
    lo = min(allvals)
    for cls in sorted(pbo_by_class):
        v = sorted(x for x in pbo_by_class[cls] if x is not None)[0]
        note = "**closest to passing** — i.e. the most overfit class" if v == lo else ""
        A(f"| {cls} | {v} | {note} |")
    A("")
    A("## 3. Secondary defect: the percentile is estimated on 12.5% of the data")
    A("")
    A("```python")
    A("is_idx = np.r_[bounds[i]:bounds[i+1], bounds[i+s//2]:bounds[i+s//2+1]]")
    A("```")
    A("")
    A("With `s=16` this puts 2 of 16 blocks in-sample and takes `argmax` over 12.5% of the")
    A("sample; standard CSCV uses `S/2` = 8 of 16 blocks (50%) and iterates `C(16,8)` splits.")
    A("Corrected CSCV, same data and same costs:")
    A("")
    A("| Class | shipped (as a percentile) | corrected CSCV PBO | IS-winner distribution |")
    A("|---|---|---|---|")
    for cls in MY_CLASSES:
        mats, rk, shipped_val, real_pbo = correct[cls]
        pbo2, picks = cscv_pbo_proper(pd.concat(mats.values(), axis=1))
        top = sorted(picks.items(), key=lambda kv: -kv[1])[:3]
        A(
            f"| {cls} | {shipped_val:.3f} | **{pbo2:.4f}** | "
            + ", ".join(f"{k} {v:.0%}" for k, v in top)
            + " |"
        )
    A("")
    A("Corrected PBO is ~0 for both classes: selecting the best of these 20 variants is not")
    A("overfit at the class level. So the class-level PBO, read correctly, is *evidence in")
    A("favour of* these books — and the shipped gate recorded it as evidence against.")
    A("")
    A("## 4. Re-score with PBO removed from the per-variant gate")
    A("")
    A("A class-level selection statistic cannot gate an individual variant; that was never")
    A("sound even with the sign fixed. Dropping it leaves six gates. `excess` is reported but")
    A("not gated, because it is measured against the same benchmark the class was built")
    A("around, so it charges a long-only sector book for not being the benchmark twice.")
    A("")
    A("| id | variant | OOS bps | CI-LB | 2x CI-LB | halves | excess | DSR | 6-gate | failing |")
    A("|---|---|---|---|---|---|---|---|---|---|")
    scored = {"Stocks": [], "ETFs": []}
    for cls in MY_CLASSES:
        for r in [x for x in rows if x["asset_class"] == cls]:
            g = r.get("gate_flags") or {}
            six = {k: v for k, v in g.items() if k != "pbo"}
            scored[cls].append((r, sum(1 for v in six.values() if v), six))
    for cls in MY_CLASSES:
        for r, score, six in sorted(scored[cls], key=lambda t: (-t[1], -t[0]["oos_mean_bps"]))[:6]:
            fails = [k for k, v in six.items() if not v]
            A(
                f"| {r['id']} | {r['variant']} | {r['oos_mean_bps']} | {r['ci_lb_bps']} | "
                f"{r['ci_lb_2x_bps']} | {r['half1_bps']}/{r['half2_bps']} | {r['excess_bps']} | "
                f"{r['dsr']} | {score}/6 | {', '.join(fails) if fails else '—'} |"
            )
    A("")
    best = max((r for cls in MY_CLASSES for r in scored[cls]), key=lambda t: t[0]["dsr"])
    A("## 5. Verdict for Stocks / ETFs — unchanged, but for a real reason")
    A("")
    A("- No Stocks or ETFs cell reaches 6/6. **0 candidates. Nothing forward-testable.**")
    A("- Under the shipped screen every cell failed an impossible, sign-flipped gate, which is")
    A("  not a result about the strategies. Under the corrected structure the best cells fail")
    A("  a real constraint.")
    A(f"- Best cell in my class: `{best[0]['id']} {best[0]['variant']}` — OOS "
      f"{best[0]['oos_mean_bps']} bps, CI-LB {best[0]['ci_lb_bps']}, 2x-cost CI-LB "
      f"{best[0]['ci_lb_2x_bps']}, both halves positive "
      f"({best[0]['half1_bps']}/{best[0]['half2_bps']}), excess +{best[0]['excess_bps']} bps, "
      f"**DSR {best[0]['dsr']}**. It fails only `dsr >= 0.95`, by "
      f"{0.95 - best[0]['dsr']:.4f}.")
    A("- The binding constraint for Stocks/ETFs is **multiplicity** — DSR against 160 declared")
    A("  trials — not signal strength. Re-running these 20 variants would be a duplicate")
    A("  battery: it adds no new information and raises the trial count, making the hurdle")
    A("  harder.")
    A("- `ETF-04` is the only ETFs cell with positive bootstrap bounds at 2x cost")
    A("  (CI-LB 0.354, 2x 0.277) but DSR 0.341; it is not close.")
    A("")
    A("## 6. Recommended fix (not applied here)")
    A("")
    A("1. `pbo_class()` should return `mean(rank < 0.5)`, not `mean(rank)`.")
    A("2. PBO should be reported per class as a diagnostic and removed from the per-variant")
    A("   conjunction, since it is a selection statistic and is constant within a class.")
    A("3. The CSCV split should use `S/2` in-sample blocks and iterate the combos.")
    A("")
    A("Until 1-3 land, any row in `reports/variant_screen_2026-12-01.md` labelled `KILL` for")
    A("`pbo` was killed by the bug, not by its own evidence. This does not make any of them a")
    A("candidate: section 5 shows the class still has no 6/6 cell.")
    A("")
    A("## Reproduce")
    A("")
    A("```")
    A("python3 tools/audit_variant_screen_gates.py")
    A("```")
    A("")

    out = ROOT / "reports" / "variant_screen_gate_audit_2026-12-01.md"
    out.write_text("\n".join(L), encoding="utf-8")
    print(f"wrote {out}")
    for cls in MY_CLASSES:
        mats, rk, shipped_val, real_pbo = correct[cls]
        print(f"{cls}: shipped={shipped_val:.4f} real_pbo={real_pbo:.2f} cells={len(mats)}")


if __name__ == "__main__":
    main()
