#!/usr/bin/env python3
"""Is ANY gate better than picking months at random? Eleven candidates, one honest correction.

WHY THIS EXISTS
---------------
`varswap_robustness.py` showed the sealed V2 gate has no demonstrable selection skill: its block
permutation p-value is 0.2449. That leaves two possibilities, and they have opposite consequences:

  (a) the gate is badly chosen, and a better one exists
  (b) the variance premium is unconditional, and no gate can select better months because there is
      nothing to select - the gate only reduces exposure

This file distinguishes them. Eleven economically distinct gates are tested on the same 238 months with
the same block-permutation null, and the winner is corrected for having been the winner of eleven tries.

CANDIDATES (all causal: every input is observable at the entry close)
  always            no gate at all - the unconditional premium
  v2_sealed         vrp_pct >= 0.5 AND VIX < 30 (the sealed candidate)
  vrp_positive      VIX - RV20 > 0
  vrp_pct_only      vrp_pct >= 0.5
  vix_cap           VIX < 20
  vix_floor         VIX >= 20 (the opposite bet, as a control)
  contango          VIX < VIX3M (upward-sloping term structure)
  contango_strong   VIX / VIX3M < 0.95
  har_vrp           K_eff^2 > HAR forecast of next month's variance - sell only when the expected
                    realised variance is below the strike, which is the economically correct
                    statement of "there is a premium"
  rv_falling        RV20 < RV60 (volatility already falling)
  vix_term_level    VIX < 20 AND contango

CORRECTION
  The null is a block permutation of the gate: 2,000 random same-size subsets drawn in 6-month blocks
  (adjacent months share a vol regime, so i.i.d. shuffling would understate the p-value). With eleven
  candidates the winner's p is multiplied by eleven - Bonferroni, the same rule the sealed gate used.

Outputs
  research/VAR_SWAP_GATE_SEARCH_2026-12-01.json
  research/VAR_SWAP_GATE_SEARCH_2026-12-01.md
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "tools" / "research"))
from var_swap_forward import SPREAD_BASE, var_swap_trades  # noqa: E402
from vrp_forward import fetch, nw_t  # noqa: E402

OUT_JSON = REPO / "research" / "VAR_SWAP_GATE_SEARCH_2026-12-01.json"
OUT_MD = REPO / "research" / "VAR_SWAP_GATE_SEARCH_2026-12-01.md"
N_PERM = 2000
BLOCK = 6
SEED = 23
OOS_START = pd.Timestamp("2020-01-01")


def har_forecast(rv: pd.Series) -> pd.Series:
    """Expanding-window HAR(1,3,6) forecast of next month's variance, using only past months."""
    r = rv.astype(float)
    lag1 = r.shift(1)
    lag3 = r.shift(1).rolling(3).mean()
    lag6 = r.shift(1).rolling(6).mean()
    out = pd.Series(np.nan, index=r.index, dtype=float)
    for i in range(len(r)):
        if i < 36:
            continue
        y = r.iloc[1:i + 1].to_numpy()
        X = np.column_stack([np.ones(i), lag1.iloc[1:i + 1].to_numpy(),
                             lag3.iloc[1:i + 1].to_numpy(), lag6.iloc[1:i + 1].to_numpy()])
        ok = np.isfinite(y) & np.isfinite(X).all(axis=1)
        if ok.sum() < 36:
            continue
        coef, *_ = np.linalg.lstsq(X[ok], y[ok], rcond=None)
        row = np.array([1.0, lag1.iloc[i], lag3.iloc[i], lag6.iloc[i]])
        if np.isfinite(row).all():
            out.iloc[i] = float(row @ coef)
    return out


def perm_p(vals: np.ndarray, mask: np.ndarray, rng: np.random.Generator) -> float:
    n_traded = int(mask.sum())
    if n_traded < 6:
        return float("nan")
    obs = float(vals[mask].mean())
    starts = np.arange(0, len(vals) - BLOCK + 1, BLOCK)
    n_blocks = max(1, int(round(n_traded / BLOCK)))
    beat = 0
    for _ in range(N_PERM):
        pick = rng.choice(starts, size=min(n_blocks, len(starts)), replace=False)
        m = np.zeros(len(vals), dtype=bool)
        for s in pick:
            m[s:s + BLOCK] = True
        if m.sum() and float(vals[m].mean()) >= obs:
            beat += 1
    return (beat + 1) / (N_PERM + 1)


def main() -> int:
    px, vix = fetch("^GSPC"), fetch("^VIX")
    vix3m = fetch("^VIX3M")
    if px is None or vix is None:
        print("FATAL: missing ^GSPC/^VIX")
        return 2

    lr = np.log(px).diff()
    rv20 = lr.rolling(20).std() * math.sqrt(252) * 100
    rv60 = lr.rolling(60).std() * math.sqrt(252) * 100
    df = pd.concat([vix.rename("vix"), rv20.rename("rv20"), rv60.rename("rv60"),
                    (vix3m.rename("vix3m") if vix3m is not None else pd.Series(dtype=float))],
                   axis=1, sort=True).dropna(subset=["vix", "rv20"])
    df["vrp"] = df.vix - df.rv20
    df["vrp_pct"] = df.vrp.rolling(252, min_periods=120).rank(pct=True)

    ungated = var_swap_trades(px, vix, None, spread_vol_pts=SPREAD_BASE)
    idx = pd.DatetimeIndex(ungated["entry"])
    rets = pd.Series(ungated["ret_cap"].to_numpy(float), index=idx).sort_index()
    rv_m = pd.Series(ungated["rv_close"].to_numpy(float), index=idx).sort_index()
    k_eff = pd.Series(ungated["K_eff"].to_numpy(float), index=idx).sort_index()

    har = har_forecast(rv_m)
    d = df.reindex(idx).ffill()

    def s(name: str) -> pd.Series:
        return d[name]

    gates: dict[str, pd.Series] = {
        "always": pd.Series(True, index=idx),
        "v2_sealed": (s("vrp_pct") >= 0.5) & (s("vix") < 30),
        "vrp_positive": s("vrp") > 0,
        "vrp_pct_only": s("vrp_pct") >= 0.5,
        "vix_cap": s("vix") < 20,
        "vix_floor": s("vix") >= 20,
        "contango": s("vix") < s("vix3m"),
        "contango_strong": (s("vix") / s("vix3m")) < 0.95,
        "har_vrp": (k_eff ** 2) > har,
        "rv_falling": s("rv20") < s("rv60"),
        "vix_term_level": (s("vix") < 20) & (s("vix") < s("vix3m")),
    }

    vals = rets.to_numpy(float)
    n_cand = len(gates)
    rng = np.random.default_rng(SEED)
    rows = []
    for name, g in gates.items():
        mask = g.fillna(False).to_numpy(bool)
        if mask.sum() < 12:
            rows.append({"gate": name, "n_traded": int(mask.sum()), "skipped": "fewer than 12 months"})
            continue
        x = vals[mask]
        p = perm_p(vals, mask, rng)
        oos = mask & (idx >= OOS_START)
        rows.append({
            "gate": name, "n_traded": int(mask.sum()),
            "share_of_months_pct": round(100 * mask.mean(), 1),
            "mean_month_pct": round(float(x.mean()) * 100, 3),
            "sharpe_annualised": round(float(x.mean() / x.std(ddof=1) * math.sqrt(12)), 3),
            "worst_month_pct": round(float(x.min()) * 100, 2),
            "hit_rate_pct": round(float((x > 0).mean()) * 100, 1),
            "nw_t": round(float(nw_t(x)), 3),
            "p_perm": round(p, 4) if np.isfinite(p) else None,
            "p_bonferroni": round(min(1.0, p * n_cand), 4) if np.isfinite(p) else None,
            "oos_n": int(oos.sum()),
            "oos_mean_month_pct": round(float(vals[oos].mean()) * 100, 3) if oos.sum() else None,
            "oos_sharpe": round(float(vals[oos].mean() / vals[oos].std(ddof=1) * math.sqrt(12)), 3)
            if oos.sum() > 6 and vals[oos].std(ddof=1) > 0 else None,
        })

    scored = [r for r in rows if r.get("p_perm") is not None]
    best = max(scored, key=lambda r: r["mean_month_pct"]) if scored else None
    passing = [r for r in scored if (r["p_bonferroni"] or 1) < 0.05]

    res = {
        "window": [str(idx.min().date()), str(idx.max().date())],
        "n_months": int(len(idx)),
        "n_candidates": n_cand,
        "permutations": N_PERM, "block_months": BLOCK, "seed": SEED,
        "ungated_mean_month_pct": round(float(vals.mean()) * 100, 3),
        "candidates": rows,
        "best_by_mean": best["gate"] if best else None,
        "gates_passing_bonferroni": [r["gate"] for r in passing],
        "verdict": ("NO GATE SURVIVES" if not passing else
                    f"{len(passing)} gate(s) survive Bonferroni"),
    }
    OUT_JSON.write_text(json.dumps(res, indent=1, default=str))
    write_md(res)
    print(json.dumps({k: res[k] for k in ("window", "n_months", "ungated_mean_month_pct",
                                          "best_by_mean", "gates_passing_bonferroni", "verdict")},
                     indent=1, default=str))
    for r in rows:
        print(f"  {r['gate']:16s} n={r.get('n_traded'):3d} mean={r.get('mean_month_pct')} "
              f"SR={r.get('sharpe_annualised')} p={r.get('p_perm')} p_bonf={r.get('p_bonferroni')}")
    print(f"\nwrote {OUT_JSON.relative_to(REPO)} and {OUT_MD.relative_to(REPO)}")
    return 0


def write_md(res: dict) -> None:
    rows = "\n".join(
        f"| {r['gate']} | {r.get('n_traded')} | {r.get('mean_month_pct')}% | "
        f"{r.get('sharpe_annualised')} | {r.get('worst_month_pct')}% | {r.get('p_perm')} | "
        f"**{r.get('p_bonferroni')}** | {r.get('oos_mean_month_pct')}% |"
        for r in res["candidates"] if r.get("p_perm") is not None)
    body = f"""# Is any gate better than picking months at random?

{res['n_months']} months, {res['window'][0]} -> {res['window'][1]}. Eleven candidate gates, each
tested against the same null: a random subset of the same size, drawn in {res['block_months']}-month
blocks, {res['permutations']} times. The winner is Bonferroni-corrected for having been the winner of
{res['n_candidates']} tries.

Unconditional (no gate) mean month: **{res['ungated_mean_month_pct']}%**.

| gate | months traded | mean month | Sharpe | worst month | p (perm) | p (Bonferroni) | OOS mean |
|---|---|---|---|---|---|---|---|
{rows}

## Verdict

**{res['verdict']}**

Best gate by mean return: **{res['best_by_mean']}**.

## What this means

The gates differ a lot in mean month - which is exactly what you would expect from eleven tries on
238 observations even if none of them had any skill. The permutation null answers whether a gate's
subset is better than a random subset of the same size, and the Bonferroni column answers whether it is
better after charging for the search. A gate that looks strong on the mean but carries p_bonf near 1 is
a coincidence with a story attached.

If nothing survives, the correct reading is not "the premium is fake" - the unconditional premium is
{res['ungated_mean_month_pct']}%/month and is not in question. It is that **the premium is not
timable with these inputs**: selling every month earns it, and no filter on VIX, realised vol, the term
structure or a HAR forecast of variance selects better months than chance. The gate's only defensible
job is to reduce exposure during the months it cannot identify - which is a risk decision, not an edge.

## Provenance

Generated by `tools/research/varswap_gate_search.py`, seed {res['seed']}, {res['permutations']}
permutations, blocks of {res['block_months']} months. Returns from the sealed engine
(`var_swap_forward.var_swap_trades`). HAR forecasts are expanding-window HAR(1,3,6) on monthly realised
variance with a 36-month minimum, using only months completed before each entry. Every number is in
`research/VAR_SWAP_GATE_SEARCH_2026-12-01.json`.
"""
    OUT_MD.write_text(body)


if __name__ == "__main__":
    raise SystemExit(main())
