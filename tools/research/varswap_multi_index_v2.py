#!/usr/bin/env python3
"""Four-market V2 re-run with the benchmark window fixed, scored without a best-of-four framing.

What was wrong with the first run (varswap_multi_index.py):
  * `oos.get("first", "2007-01-01")` always returned the default because stats() emits no "first"
    key, so buy-and-hold Sharpe covered 2007-2026 while the strategy covered 2020-01..2026-10.
  * no clause was actually evaluated - it reported "beats own buy-and-hold" only, and the write-up
    then treated the one market clearing t>=2 as evidence about the premium.

This script applies the SEALED five clauses (var_swap_forward.py gate) to each market, with each
market's own buy-and-hold as its benchmark, and then answers the selection problem two ways:
  1. count how many of the four markets pass - the inference follows from the COUNT, not the best;
  2. an equal-weight four-market sleeve, which is a single pre-specified portfolio rather than a
     choice among four, and is therefore immune to the best-of-four objection.
Bonferroni is applied to the per-market t statistics because four markets were tested.

Benchmark conventions are reported two ways on purpose: the sealed engine compared a monthly
additive strategy Sharpe against a DAILY (sqrt(252)) benchmark Sharpe, and compared an ADDITIVE
strategy drawdown against a COMPOUNDED benchmark drawdown. Both are mismatches. The primary column
here is the like-for-like one (monthly, additive); the sealed-convention column is kept so any
change of verdict is visible instead of silent.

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
    """(daily simple returns, month-end simple returns) for a buy-and-hold of the index."""
    daily = (np.exp(np.log(px).diff()) - 1).dropna()
    monthly = px.resample("ME").last().pct_change().dropna()
    return daily, monthly


def two_sided_p(t: float) -> float:
    if not np.isfinite(t):
        return 1.0
    return float(math.erfc(abs(t) / math.sqrt(2)))


def evaluate(code: str, idx: str, vol: str) -> dict | None:
    px, vx = fetch(idx), load_vol(vol)
    if px is None or vx is None:
        return None
    tr = var_swap_trades(px, vx, build_gate(px, vx))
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

    s2 = dict(s)
    s2["attrs"] = {"trials": N_MARKETS}            # DSR penalised for four markets tested
    oos_a = oos.copy()
    oos_a.attrs = s2["attrs"]
    d = dsr(oos_a)

    is_stats = stats(is_)
    # Sealed clauses, benchmark = this market's own buy-and-hold, like-for-like convention.
    clauses = {
        "net_return_positive": s["ann_pct"] > 0,
        "sharpe_beats_own_bh": s["sharpe"] > b_month["sharpe"],
        "mdd_within_1p5x_own_bh": s["mdd_additive_pct"] >= 1.5 * b_month["mdd_additive_pct"],
        "years_positive_ge_70pct": s["years_positive_share"] >= 0.70,
        "nw_t_ge_2": s["nw_t"] >= 2.0,
    }
    # Same clauses under the sealed engine's mismatched conventions, to show what changes.
    clauses_sealed = {
        "net_return_positive": s["ann_pct"] > 0,
        "sharpe_beats_own_bh": s["sharpe"] > b_daily["sharpe"],
        "mdd_within_1p5x_own_bh": s["mdd_additive_pct"] >= 1.5 * b_daily["mdd_compounded_pct"],
        "years_positive_ge_70pct": s["years_positive_share"] >= 0.70,
        "nw_t_ge_2": s["nw_t"] >= 2.0,
    }
    p = two_sided_p(s["nw_t"])
    return {
        "name": code, "index": idx, "vol_index": vol,
        "n_months": int(len(tr)), "traded": int(tr.traded.sum()),
        "oos": s, "is": is_stats,
        "is_sign_consistent": bool(np.isfinite(is_stats.get("sharpe", np.nan))
                                   and np.sign(is_stats["sharpe"]) == np.sign(s["sharpe"])),
        "dsr_4trials": d.get("dsr", float("nan")),
        "benchmark_like_for_like": b_month,
        "benchmark_sealed_convention": b_daily,
        "clauses": clauses, "n_passed": int(sum(clauses.values())),
        "clauses_sealed_conv": clauses_sealed, "n_passed_sealed_conv": int(sum(clauses_sealed.values())),
        "p_two_sided": p, "p_bonferroni_4": min(1.0, p * N_MARKETS),
        "oos_returns": oos,
        "bh_monthly": bh_month,
    }


def main() -> int:
    rows, skipped = {}, {}
    for code, idx, vol, _n in MARKETS:
        r = evaluate(code, idx, vol)
        if r is None:
            skipped[code] = "data unavailable or too few gated months"
            print(f"{code:5s} SKIP")
            continue
        rows[code] = r
        o, b = r["oos"], r["benchmark_like_for_like"]
        print(f"{code:5s} OOS {o['first']}..{o['last']} n={o['n']:3d} | SR {o['sharpe']:+5.2f} "
              f"ann {o['ann_pct']:+7.2f}% MDD {o['mdd_additive_pct']:7.2f}% t {o['nw_t']:+5.2f} | "
              f"B&H SR {b['sharpe']:+5.2f} MDD {b['mdd_additive_pct']:7.2f}% | "
              f"clauses {r['n_passed']}/5 | p_bonf {r['p_bonferroni_4']:.4f}")

    # ---- equal-weight four-market sleeve: one pre-specified portfolio, no selection involved
    # Strict intersection: every month must carry all four markets, otherwise a month in which only
    # one market traded silently becomes that market's return rather than an equal-weight basket.
    rets = pd.DataFrame({k: v["oos_returns"] for k, v in rows.items()}).sort_index()
    common = rets.dropna(how="any")
    dropped = int(len(rets) - len(common))
    sleeve = common.mean(axis=1)
    bh = pd.DataFrame({k: v["bh_monthly"] for k, v in rows.items()}).sort_index()
    bh_eq = bh.dropna(how="any").mean(axis=1)
    bh_eq = bh_eq[(bh_eq.index >= sleeve.index.min()) & (bh_eq.index <= sleeve.index.max())]
    sl, sl_bh = stats(sleeve), stats(bh_eq)
    sl_clauses = {
        "net_return_positive": sl["ann_pct"] > 0,
        "sharpe_beats_own_bh": sl["sharpe"] > sl_bh["sharpe"],
        "mdd_within_1p5x_own_bh": sl["mdd_additive_pct"] >= 1.5 * sl_bh["mdd_additive_pct"],
        "years_positive_ge_70pct": sl["years_positive_share"] >= 0.70,
        "nw_t_ge_2": sl["nw_t"] >= 2.0,
    }

    n_pass = sum(1 for v in rows.values() if v["n_passed"] == 5)
    n_beat = sum(1 for v in rows.values() if v["clauses"]["sharpe_beats_own_bh"])
    out = {
        "protocol": "research/VAR_SWAP_PREREG_2026-11-30.md (V2 gate, applied per market)",
        "benchmark_fix": ("buy-and-hold now measured over the identical OOS window; previously "
                          "2007-2026 vs a strategy over 2020-2026 because stats() has no 'first' key"),
        "convention_note": ("primary = monthly additive on both sides (like-for-like); the sealed "
                            "engine compared monthly additive strategy vs daily sqrt(252) benchmark "
                            "and additive strategy MDD vs compounded benchmark MDD"),
        "multiple_testing": {"n_markets": N_MARKETS, "bonferroni_alpha": 0.05 / N_MARKETS,
                             "t_needed_bonferroni": 2.498},
        "markets": {k: {kk: vv for kk, vv in v.items() if kk not in ("oos_returns", "bh_monthly")}
                    for k, v in rows.items()},
        "equal_weight_sleeve": {"oos": sl, "benchmark": sl_bh, "clauses": sl_clauses,
                                "n_passed": int(sum(sl_clauses.values())),
                                "construction": "strict intersection, all four markets each month",
                                "months_dropped_for_missing_constituent": dropped,
                                "n_constituents": len(rows)},
        "skipped": skipped,
        "counts": {"markets_passing_all_5": n_pass, "markets_beating_own_bh": n_beat,
                   "markets_tested": len(rows)},
    }
    out["reading"] = (
        f"{n_pass} of {len(rows)} markets pass all five sealed clauses and {n_beat} beat their own "
        f"buy-and-hold. The inference is taken from those counts and from the equal-weight sleeve, "
        f"not from the single best market: a premium that is real but thin would show a majority "
        f"passing and a sleeve that clears its benchmark; a best-of-four artefact would not.")

    print(f"\nequal-weight sleeve: SR {sl['sharpe']:+.2f} ann {sl['ann_pct']:+.2f}% "
          f"MDD {sl['mdd_additive_pct']:.2f}% t {sl['nw_t']:+.2f} | B&H {sl_bh['sharpe']:+.2f} "
          f"| clauses {sum(sl_clauses.values())}/5")
    print(f"markets passing all 5: {n_pass}/{len(rows)} | beating own B&H: {n_beat}/{len(rows)}")
    OUT.write_text(json.dumps(out, indent=1, default=float))
    print("wrote", OUT.relative_to(REPO))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
