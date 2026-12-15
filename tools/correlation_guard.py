#!/usr/bin/env python3
"""R10 cross-asset correlation guard (stdlib only).

Rule (OVERALL Section 4, R10, 2026-12-15):
  - every candidate sleeve reports factor betas to SPY, HYG, TLT, GLD, CARRY;
  - pairwise |corr| > 0.6 => merge the two sleeves into one sleeve;
  - correlated trials count ONCE: independent trial count = number of merged clusters.

This tool is the deterministic gate. It consumes a JSON snapshot where each sleeve
has period returns (entry, exit, ret) plus the factor returns measured over the SAME
period windows, then computes OLS betas (with intercept), R^2, pairwise monthly
return correlations (period returns grouped by exit month), merges correlated
sleeves with union-find, and exits 2 in --strict mode if any sleeve/pair cannot be
certified (insufficient overlap).

Input JSON shape:
{
  "generated_at_utc": "...",
  "required_factors": ["SPY", "HYG", "TLT", "GLD", "CARRY"],
  "sources": {...},
  "sleeves": {
    "NAME": {
      "unit_factor": 1.0,
      "periods": [
        {"entry": "YYYY-MM-DD", "exit": "YYYY-MM-DD", "ret": 0.0123,
         "factors": {"SPY": 0.01, "HYG": 0.002, "TLT": -0.001, "GLD": 0.003, "CARRY": 0.004}}
      ]
    }
  }
}
"""
from __future__ import annotations

import argparse
import collections
import json
import math
import sys
from typing import Dict, List, Optional, Sequence, Tuple

DEFAULT_FACTORS = ["SPY", "HYG", "TLT", "GLD", "CARRY"]


def _solve_linear(a: List[List[float]], b: List[float]) -> List[float]:
    """Solve a.x = b by Gaussian elimination with partial pivoting."""
    n = len(a)
    m = [row[:] + [b[i]] for i, row in enumerate(a)]
    for col in range(n):
        piv = max(range(col, n), key=lambda r: abs(m[r][col]))
        if abs(m[piv][col]) < 1e-12:
            raise ValueError("singular normal equations")
        if piv != col:
            m[col], m[piv] = m[piv], m[col]
        pv = m[col][col]
        for j in range(col, n + 1):
            m[col][j] /= pv
        for r in range(n):
            if r == col:
                continue
            f = m[r][col]
            if f == 0.0:
                continue
            for j in range(col, n + 1):
                m[r][j] -= f * m[col][j]
    return [m[i][n] for i in range(n)]


def ols(y: Sequence[float], x_rows: Sequence[Sequence[float]]) -> Dict[str, object]:
    """OLS y = alpha + sum(beta_i * x_i). Returns alpha, betas, r2, n."""
    p = len(x_rows[0]) if x_rows else 0
    n = len(y)
    k = p + 1
    xtx = [[0.0] * k for _ in range(k)]
    xty = [0.0] * k
    for yi, xr in zip(y, x_rows):
        row = [1.0] + list(xr)
        for i in range(k):
            xty[i] += row[i] * yi
            for j in range(k):
                xtx[i][j] += row[i] * row[j]
    coef = _solve_linear(xtx, xty)
    pred = [(coef[0] + sum(coef[i + 1] * x for i, x in enumerate(xr))) for xr in x_rows]
    ybar = sum(y) / n if n else 0.0
    sst = sum((v - ybar) ** 2 for v in y)
    ssr = sum((v - pv) ** 2 for v, pv in zip(y, pred))
    r2 = (1.0 - ssr / sst) if sst > 0 else None
    return {"alpha": coef[0], "betas": coef[1:], "r2": r2, "n": n}


def pearson(x: Sequence[float], y: Sequence[float]) -> Optional[float]:
    n = len(x)
    if n < 2:
        return None
    mx = sum(x) / n
    my = sum(y) / n
    num = sum((a - mx) * (b - my) for a, b in zip(x, y))
    dx = sum((a - mx) ** 2 for a in x)
    dy = sum((b - my) ** 2 for b in y)
    if dx <= 0 or dy <= 0:
        return None
    return num / math.sqrt(dx * dy)


def monthly_series(periods: Sequence[dict]) -> Dict[str, float]:
    """Group period returns by exit month; mean within a month."""
    g: Dict[str, List[float]] = collections.defaultdict(list)
    for p in periods:
        ex = str(p.get("exit", ""))[:7]
        if len(ex) == 7 and isinstance(p.get("ret"), (int, float)):
            g[ex].append(float(p["ret"]))
    return {k: sum(v) / len(v) for k, v in g.items()}


class UnionFind:
    def __init__(self, items: Sequence[str]):
        self.parent = {x: x for x in items}

    def find(self, x: str) -> str:
        while self.parent[x] != x:
            self.parent[x] = self.parent[self.parent[x]]
            x = self.parent[x]
        return x

    def union(self, a: str, b: str) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.parent[rb] = ra


def evaluate(payload: dict, threshold: float = 0.6, min_n: int = 24) -> dict:
    factors: List[str] = list(payload.get("required_factors") or DEFAULT_FACTORS)
    sleeves: Dict[str, dict] = payload.get("sleeves") or {}
    flags: List[str] = []
    details: Dict[str, dict] = {}
    series: Dict[str, Dict[str, float]] = {}

    for name, spec in sleeves.items():
        periods = list(spec.get("periods") or [])
        aligned: List[dict] = []
        for p in periods:
            f = p.get("factors") or {}
            if isinstance(p.get("ret"), (int, float)) and all(isinstance(f.get(k), (int, float)) for k in factors):
                aligned.append(p)
        missing = [k for k in factors if any(not isinstance((p.get("factors") or {}).get(k), (int, float)) for p in periods)]
        status = "OK"
        entry: Dict[str, object] = {"periods_total": len(periods), "n_aligned": len(aligned)}
        if len(aligned) < min_n:
            status = "INSUFFICIENT_DATA"
            flags.append(f"{name}: n_aligned={len(aligned)} < min_n={min_n}")
        else:
            y = [float(p["ret"]) for p in aligned]
            xrows = [[float(p["factors"][k]) for k in factors] for p in aligned]
            fit = ols(y, xrows)
            entry.update({
                "alpha_bp": round(fit["alpha"] * 1e4, 2),
                "betas": {k: round(b, 4) for k, b in zip(factors, fit["betas"])},
                "r2": round(fit["r2"], 4) if fit["r2"] is not None else None,
            })
        entry["status"] = status
        entry["missing_factors"] = missing
        details[name] = entry
        series[name] = monthly_series(periods)

    names = list(sleeves.keys())
    pairs: List[dict] = []
    uf = UnionFind(names)
    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            a, b = names[i], names[j]
            ks = sorted(set(series[a]) & set(series[b]))
            corr = pearson([series[a][k] for k in ks], [series[b][k] for k in ks]) if len(ks) >= min_n else None
            merge = bool(corr is not None and abs(corr) > threshold)
            if corr is None:
                flags.append(f"pair {a} vs {b}: overlap_months={len(ks)} < min_n={min_n}; independence NOT certified")
            if merge:
                uf.union(a, b)
            pairs.append({"a": a, "b": b, "n_months": len(ks), "corr": round(corr, 4) if corr is not None else None,
                          "abs_corr_gt_threshold": merge})

    clusters_map: Dict[str, List[str]] = collections.defaultdict(list)
    for n in names:
        clusters_map[uf.find(n)].append(n)
    clusters = sorted([sorted(v) for v in clusters_map.values()])

    gate_pass = all(d["status"] == "OK" for d in details.values()) and all(p["corr"] is not None for p in pairs)
    return {
        "rule": "R10 correlation guard: factor betas (SPY,HYG,TLT,GLD,CARRY); pairwise |corr|>threshold merges sleeves; correlated trials count once",
        "threshold": threshold,
        "min_n": min_n,
        "factor_names": factors,
        "sleeves": details,
        "pairs": pairs,
        "clusters": clusters,
        "trials_reported": len(names),
        "independent_trial_count": len(clusters),
        "gate_pass": gate_pass,
        "flags": flags,
    }


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="R10 cross-asset correlation guard")
    ap.add_argument("--input", required=True)
    ap.add_argument("--out", default="")
    ap.add_argument("--threshold", type=float, default=0.6)
    ap.add_argument("--min-n", type=int, default=24)
    ap.add_argument("--strict", action="store_true", help="exit 2 when gate_pass is false")
    args = ap.parse_args(argv)
    with open(args.input, "r", encoding="utf-8") as fh:
        payload = json.load(fh)
    result = evaluate(payload, threshold=args.threshold, min_n=args.min_n)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as fh:
            json.dump(result, fh, indent=2, sort_keys=True)
    print("sleeves=%d independent=%d gate_pass=%s clusters=%s" % (
        result["trials_reported"], result["independent_trial_count"], result["gate_pass"],
        "; ".join("+".join(c) for c in result["clusters"])))
    for n, d in sorted(result["sleeves"].items()):
        print("  %s: n=%s status=%s alpha_bp=%s r2=%s betas=%s" % (
            n, d.get("n_aligned"), d.get("status"), d.get("alpha_bp"), d.get("r2"), d.get("betas")))
    for p in result["pairs"]:
        print("  pair %s~%s n_months=%d corr=%s merged=%s" % (p["a"], p["b"], p["n_months"], p["corr"], p["abs_corr_gt_threshold"]))
    if args.strict and not result["gate_pass"]:
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
