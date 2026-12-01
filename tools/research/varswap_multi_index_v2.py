#!/usr/bin/env python3
"""Four-market V2 gate: corrected benchmark, measured costs, no best-of-four framing.

Two defects fixed relative to varswap_multi_index.py:
  * `oos.get("first", "2007-01-01")` always returned the default (stats() emits no "first" key), so
    buy-and-hold Sharpe covered 2007-2026 while the strategy covered 2020-01..2026-10.
  * no clause was evaluated at all - it reported "beats own buy-and-hold" only, and the write-up then
    read the one market clearing t>=2 as replication.

Third input fixed: the 0.75 vol-point dealer spread was charged to every market. It is now replaced
by the measured replica half-spread where a free chain exists (varswap_strip_multi.py):
SPX 0.230, NDX 1.350, RUT 0.699. SX5E has no free chain and keeps the sealed 0.75, flagged as such.

Selection is handled three ways:
  1. sealed five clauses per market, each market against its OWN buy-and-hold over the identical window;
  2. the inference comes from the COUNT of passing markets, plus Bonferroni over the four tested;
  3. an equal-weight sleeve built as a strict intersection, which is one portfolio, not a choice.

Both cost regimes are reported so the effect of the measurement is visible rather than folded in.

Outputs
  research/VAR_SWAP_MULTI_INDEX_V2_2026-12-01.json
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[2]
OUT = REPO / "research" / "VAR_SWAP_MULTI_INDEX_V2_2026-12-01.json"
sys.path.insert(0, str(REPO / "tools" / "research"))
from var_swap_forward import var_swap_trades  # noqa: E402
from vrp_forward import dsr, fetch, nw_t, window, window_is  # noqa: E402
from varswap_multi_index import MARKETS, build_gate, load_vol  # noqa: E402

N_MARKETS = len(MARKETS)          # multiple-testing count, fixed before the run
SEALED_SPREAD = 0.75

# Measured replica half-spreads in vol points (tools/research/varswap_strip_multi.py, snapshot
# 2026-12-01, 30 DTE). SX5E has no free chain, so it falls back to the sealed assumption.
MEASURED_SPREADS = {"SPX": 0.230, "NDX": 1.350, "RUT": 0.699}


def additive_mdd(p: pd.Series) -> float:
    eq = p.fillna(0.0).cumsum()
    return float((eq - eq.cummax()).min())


def compounded_mdd(p: pd.Series) -> float:
    eq = (1.0 + p.fillna(0.0)).cumprod()
    return float((eq / eq.cummax() - 1.0).min())


def stats(ret: pd.Series, ppy: int = 12) -> dict:
    p = pd.Series(ret, dtype=float).dropna()
    if len(p) < 12 or p.std(ddof=1) == 0:
        return {}
    return {"n": int(len(p)), "sharpe": float(p.mean() / p.std(ddof=1) * math.sqrt(ppy)),
            "ann_pct": float(p.mean() * ppy * 100),
            "mdd_additive_pct": additive_mdd(p) * 100,
            "mdd_compounded_pct": compounded_mdd(p) * 100,
            "nw_t": nw_t(p.to_numpy(), 3),
            "years_positive_share": float(np.mean([g.sum() > 0 for _, g in p.groupby(p.index.year)])),
            "first": str(p.index.min().date()), "last": str(p.index.max().date())}


def bh_series(px: pd.Series) -> tuple[pd.Series, pd.Series]:
    daily = (np.exp(np.log(px).diff()) - 1).dropna()
    monthly = px.resample("ME").last().pct_change().dropna()
    return daily, monthly


def two_sided_p(t: float) -> float:
    if not np.isfinite(t):
        return 1.0
    return float(math.erfc(abs(t) / math.sqrt(2)))


def evaluate(code: str, idx: str, vol: str, spread: float) -> dict | None:
    px, vx = fetch(idx), load_vol(vol)
    if px is None or vx is None:
        return None
    tr = var_swap_trades(px, vx, build_gate(px, vx), spread_vol_pts=spread)
    if not len(tr) or int(tr.traded.sum()) < 24:
        return None

    ret = pd.Series(tr.ret_cap.to_numpy(), index=tr.entry).dropna()
    oos, is_ = window(ret), window_is(ret)
    if len(oos) < 24:
        return None

    s = stats(oos)
    d_daily, d_month = bh_series(px)
    lo, hi = oos.index.min(), oos.index.max()
    bh_daily = d_daily[(d_daily.index >= lo) & (d_daily.index <= hi)]
    bh_month = d_month[(d_month.index >= lo) & (d_month.index <= hi)]
    b_daily = stats(bh_daily, 252)                 # sealed engine's convention
    b_month = stats(bh_month, 12)                  # like-for-like convention

    oos_a = oos.copy()
    oos_a.attrs = {"trials": N_MARKETS}            # DSR penalised for four markets tested
    d = dsr(oos_a)
    is_stats = stats(is_)

    clauses = {
        "net_return_positive": s["ann_pct"] > 0,
        "sharpe_beats_own_bh": s["sharpe"] > b_month["sharpe"],
        "mdd_within_1p5x_own_bh": s["mdd_additive_pct"] >= 1.5 * b_month["mdd_additive_pct"],
        "years_positive_ge_70pct": s["years_positive_share"] >= 0.70,
        "nw_t_ge_2": s["nw_t"] >= 2.0,
    }
    clauses_sealed = dict(clauses)
    clauses_sealed["sharpe_beats_own_bh"] = s["sharpe"] > b_daily["sharpe"]
    clauses_sealed["mdd_within_1p5x_own_bh"] = (
        s["mdd_additive_pct"] >= 1.5 * b_daily["mdd_compounded_pct"])

    p = two_sided_p(s["nw_t"])
    return {
        "name": code, "index": idx, "vol_index": vol, "spread_vol_pts": spread,
        "n_months": int(len(tr)), "traded": int(tr.traded.sum()),
        "oos": s, "is": is_stats,
        "is_sign_consistent": bool(np.isfinite(is_stats.get("sharpe", np.nan))
                                   and np.sign(is_stats["sharpe"]) == np.sign(s["sharpe"])),
        "dsr_4trials": d.get("dsr", float("nan")),
        "benchmark_like_for_like": b_month,
        "benchmark_sealed_convention": b_daily,
        "clauses": clauses, "n_passed": int(sum(clauses.values())),
        "clauses_sealed_conv": clauses_sealed,
        "n_passed_sealed_conv": int(sum(clauses_sealed.values())),
        "p_two_sided": p, "p_bonferroni_4": min(1.0, p * N_MARKETS),
        "oos_returns": oos, "bh_monthly": bh_month,
    }


def run_all(spreads: dict[str, float]) -> tuple[dict, dict]:
    rows, skipped = {}, {}
    for code, idx, vol, _n in MARKETS:
        r = evaluate(code, idx, vol, spreads.get(code, SEALED_SPREAD))
        if r is None:
            skipped[code] = "data unavailable or too few gated months"
            continue
        rows[code] = r
    return rows, skipped


def sleeve_of(rows: dict) -> dict:
    """Equal weight across markets; every retained month must carry all constituents."""
    rets = pd.DataFrame({k: v["oos_returns"] for k, v in rows.items()}).sort_index()
    common = rets.dropna(how="any")
    dropped = int(len(rets) - len(common))
    sl = stats(common.mean(axis=1))
    bh = pd.DataFrame({k: v["bh_monthly"] for k, v in rows.items()}).sort_index()
    bh_eq = bh.dropna(how="any").mean(axis=1)
    bh_eq = bh_eq[(bh_eq.index >= pd.Timestamp(sl["first"])) & (bh_eq.index <= pd.Timestamp(sl["last"]))]
    sb = stats(bh_eq)
    cl = {
        "net_return_positive": sl["ann_pct"] > 0,
        "sharpe_beats_own_bh": sl["sharpe"] > sb["sharpe"],
        "mdd_within_1p5x_own_bh": sl["mdd_additive_pct"] >= 1.5 * sb["mdd_additive_pct"],
        "years_positive_ge_70pct": sl["years_positive_share"] >= 0.70,
        "nw_t_ge_2": sl["nw_t"] >= 2.0,
    }
    return {"oos": sl, "benchmark": sb, "clauses": cl, "n_passed": int(sum(cl.values())),
            "construction": "strict intersection, all constituents each month",
            "months_dropped_for_missing_constituent": dropped, "n_constituents": len(rows)}


def summarise(rows: dict, sl: dict) -> dict:
    return {"markets_passing_all_5": sum(1 for v in rows.values() if v["n_passed"] == 5),
            "markets_beating_own_bh": sum(1 for v in rows.values()
                                          if v["clauses"]["sharpe_beats_own_bh"]),
            "markets_t_clause": sum(1 for v in rows.values() if v["clauses"]["nw_t_ge_2"]),
            "markets_mdd_clause": sum(1 for v in rows.values()
                                      if v["clauses"]["mdd_within_1p5x_own_bh"]),
            "markets_surviving_bonferroni": [k for k, v in rows.items()
                                             if v["p_bonferroni_4"] <= 0.05],
            "sleeve_clauses": sl["n_passed"], "markets_tested": len(rows)}


def main() -> int:
    spreads = {c: MEASURED_SPREADS.get(c, SEALED_SPREAD) for c, *_ in MARKETS}
    rows, skipped = run_all(spreads)
    rows75, _ = run_all({c: SEALED_SPREAD for c, *_ in MARKETS})
    sl, sl75 = sleeve_of(rows), sleeve_of(rows75)

    for code, v in rows.items():
        o, b, o75 = v["oos"], v["benchmark_like_for_like"], rows75[code]["oos"]
        print(f"{code:5s} spread {v['spread_vol_pts']:5.3f} | SR {o['sharpe']:+5.2f} "
              f"(at 0.75: {o75['sharpe']:+5.2f}) ann {o['ann_pct']:+7.2f}% "
              f"MDD {o['mdd_additive_pct']:7.2f}% t {o['nw_t']:+5.2f} | "
              f"B&H SR {b['sharpe']:+5.2f} limit {1.5 * b['mdd_additive_pct']:7.2f}% | "
              f"clauses {v['n_passed']}/5 | p_bonf {v['p_bonferroni_4']:.4f}")

    out = {
        "protocol": "research/VAR_SWAP_PREREG_2026-11-30.md (V2 gate, applied per market)",
        "primary_mode": "measured replica cost where a free chain exists",
        "spreads_used": {c: {"spread_vol_pts": s,
                             "source": "measured snapshot 2026-12-01"
                             if c in MEASURED_SPREADS else
                             "sealed assumption (no free chain for this market)"}
                         for c, s in spreads.items()},
        "benchmark_fix": ("buy-and-hold measured over the identical OOS window; previously 2007-2026 "
                          "vs a strategy over 2020-2026 because stats() has no 'first' key"),
        "convention_note": ("primary = monthly additive on both sides (like-for-like); the sealed "
                            "engine compared monthly additive strategy vs daily sqrt(252) benchmark "
                            "and additive strategy MDD vs compounded benchmark MDD"),
        "multiple_testing": {"n_markets": N_MARKETS, "bonferroni_alpha": 0.05 / N_MARKETS,
                             "t_needed_bonferroni": 2.498},
        "markets": {k: {kk: vv for kk, vv in v.items() if kk not in ("oos_returns", "bh_monthly")}
                    for k, v in rows.items()},
        "markets_at_sealed_0p75": {k: {kk: vv for kk, vv in v.items()
                                       if kk not in ("oos_returns", "bh_monthly")}
                                   for k, v in rows75.items()},
        "equal_weight_sleeve": sl,
        "equal_weight_sleeve_at_sealed_0p75": sl75,
        "counts": summarise(rows, sl),
        "counts_at_sealed_0p75": summarise(rows75, sl75),
        "skipped": skipped,
    }
    c = out["counts"]
    out["reading"] = (
        f"With measured costs and a like-for-like benchmark, {c['markets_passing_all_5']} of "
        f"{c['markets_tested']} markets pass all five sealed clauses, {c['markets_beating_own_bh']} "
        f"beat their own buy-and-hold, {c['markets_mdd_clause']} clear the drawdown clause and "
        f"{len(c['markets_surviving_bonferroni'])} survives Bonferroni. The equal-weight sleeve scores "
        f"{c['sleeve_clauses']}/5. The inference is taken from those counts, not from the best market.")

    print(f"\nsleeve (measured cost): SR {sl['oos']['sharpe']:+.2f} ann {sl['oos']['ann_pct']:+.2f}% "
          f"MDD {sl['oos']['mdd_additive_pct']:.2f}% t {sl['oos']['nw_t']:+.2f} | "
          f"B&H {sl['benchmark']['sharpe']:+.2f} | {sl['n_passed']}/5 "
          f"(n={sl['oos']['n']}, dropped {sl['months_dropped_for_missing_constituent']})")
    print(f"sleeve (sealed 0.75): SR {sl75['oos']['sharpe']:+.2f} t {sl75['oos']['nw_t']:+.2f} "
          f"| {sl75['n_passed']}/5")
    print(f"\ncounts: {c}")
    OUT.write_text(json.dumps(out, indent=1, default=float))
    print("wrote", OUT.relative_to(REPO))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
