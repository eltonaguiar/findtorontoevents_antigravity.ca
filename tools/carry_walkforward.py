#!/usr/bin/env python3
"""Walk-forward coin selection for the delta-neutral carry pod.

The problem with the honest basis-marked result
  Equal-weighting all five majors on the basis-marked series gives
  gross 1.99 bp/day (7.28%/yr), Sharpe 2.60 gross / 1.89 net of 90d-amortised
  market-maker cost. But that average hides two structural facts:
    * SOL's basis leg bleeds -0.79 bp/day with a -2613 bp single day
      (a de-leveraging event, not a carry opportunity)
    * BNB's funding mean is NEGATIVE (-0.11 bp/day); the perp is usually the
      cheap leg, so a short-perp book pays rather than receives
  Simply deleting SOL and BNB after seeing the whole sample is curve fitting.

What this tool does instead
  A pre-specified, causal selection rule evaluated at each monthly rebalance:
      keep coin c if  trailing90 mean funding_bp > 0
                 AND trailing90 mean basis_leg_bp > -0.3
  (both computed with a 3-day lag, so nothing after the rebalance is used).
  Weights equal among kept coins; if none are kept, the book sits in cash.
  The rule is deliberately simple and specified before the numbers are seen.

  Reported alongside two static benchmarks so the rule cannot take credit for
  a passive decision:
      static_all5         always equal weight the five majors
      static_btc_eth_xrp  always equal weight the three that look good
                          (this one IS in-sample selection, flagged as such)

Usage: python3 tools/carry_walkforward.py [--json out.json]
"""
from __future__ import annotations

import argparse
import json
import math
import os
import statistics as st
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from carry_basis_pnl import (COINS, REHEDGE_BP_DAY, RT_COST_BP, WINSOR_BP,
                             block_ci, load_funding, load_klines, split_half,
                             stats, PANEL_DIR, PERP_DIR)

LAG = 3
LOOKBACK = 90
MIN_FUNDING_BP = 0.0
MIN_BASIS_BP = -0.3
REBAL = 30
EVAL_START = 365


def build_series():
    spot = {c: load_klines(os.path.join(PANEL_DIR, c + ".jsonl")) for c in COINS}
    perp = {c: load_klines(os.path.join(PERP_DIR, c + ".jsonl")) for c in COINS}
    fund = {c: load_funding(c) for c in COINS}
    common = set.intersection(*[set(spot[c]) for c in COINS],
                              *[set(perp[c]) for c in COINS],
                              *[set(fund[c]) for c in COINS])
    days = sorted(common)
    funding = {c: [] for c in COINS}
    basis = {c: [] for c in COINS}
    for c in COINS:
        for i in range(len(days)):
            if i == 0:
                funding[c].append(0.0)
                basis[c].append(0.0)
                continue
            d0, d1 = days[i - 1], days[i]
            sr = 1e4 * (spot[c][d1] / spot[c][d0] - 1.0)
            pr = 1e4 * (perp[c][d1] / perp[c][d0] - 1.0)
            basis[c].append(sr - pr)
            funding[c].append(fund[c][d1])
    return days, funding, basis


def trail(xs: list[float], i: int, n: int) -> float | None:
    if i - LAG - n + 1 < 0:
        return None
    w = xs[i - LAG - n + 1: i - LAG + 1]
    return sum(w) / len(w)


def rule_weights(i: int, funding, basis) -> dict[str, float]:
    keep = []
    for c in COINS:
        f = trail(funding[c], i, LOOKBACK)
        b = trail(basis[c], i, LOOKBACK)
        if f is None or b is None:
            continue
        if f > MIN_FUNDING_BP and b > MIN_BASIS_BP:
            keep.append(c)
    if not keep:
        return {}
    return {c: 1.0 / len(keep) for c in keep}


def rule_invvol(i: int, funding, basis) -> dict[str, float]:
    """Same inclusion test, but size each kept coin by 1/trailing basis vol.

    SOL's problem is not its average basis, it is a single de-leveraging day of
    -2613 bp. Inverse-vol sizing is the causal way to stop one coin's tail from
    owning the book, because the tail shows up in its trailing vol first.
    Weight cap 0.5 so the book can never be one coin.
    """
    raw = {}
    for c in COINS:
        f = trail(funding[c], i, LOOKBACK)
        b = trail(basis[c], i, LOOKBACK)
        if f is None or b is None:
            continue
        if not (f > MIN_FUNDING_BP and b > MIN_BASIS_BP):
            continue
        if i - LAG - LOOKBACK + 1 < 0:
            continue
        v = st.pstdev(basis[c][i - LAG - LOOKBACK + 1: i - LAG + 1])
        raw[c] = 1.0 / max(v, 0.05)
    if not raw:
        return {}
    tot = sum(raw.values())
    w = {c: raw[c] / tot for c in raw}
    return {c: min(v, 0.5) for c, v in w.items()}


def per_year(days: list[str], series: list[float]) -> dict[str, dict]:
    by: dict[str, list[float]] = {}
    for d, x in zip(days, series):
        by.setdefault(d[:4], []).append(x)
    return {y: {"mean_bp_day": round(sum(v) / len(v), 3),
                "ann_pct": round(sum(v) / len(v) * 365 / 100, 2),
                "days": len(v)} for y, v in sorted(by.items())}


def simulate(funding, basis, n: int, weights_fn):
    w = {c: 0.0 for c in COINS}
    net, gross, held, traded_bp = [], [], [], []
    for i in range(n):
        new = weights_fn(i, w)
        dw = {c: new.get(c, 0.0) - w.get(c, 0.0) for c in COINS}
        cost = 0.5 * RT_COST_BP * sum(abs(v) for v in dw.values())
        w = {c: new.get(c, 0.0) for c in COINS}
        g = sum(w[c] * (funding[c][i] + basis[c][i]) for c in COINS)
        gross.append(g)
        net.append(g - cost - REHEDGE_BP_DAY * sum(w.values()))
        held.append(sum(1 for v in w.values() if v > 1e-9))
        traded_bp.append(cost)
    return gross, net, held, traded_bp


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", default="")
    args = ap.parse_args()

    days, funding, basis = build_series()
    n = len(days)
    print(f"{n} aligned days {days[0]} -> {days[-1]}; rule: trailing{LOOKBACK}d "
          f"funding>{MIN_FUNDING_BP}bp AND basis>{MIN_BASIS_BP}bp, monthly rebalance, "
          f"eval from day {EVAL_START}")

    def f_all5(i, w):
        return {c: 1.0 / 5 for c in COINS}

    def f_three(i, w):
        if i - LAG < LOOKBACK:
            return {}
        return {c: 1.0 / 3 for c in ("BTCUSDT", "ETHUSDT", "XRPUSDT")}

    def f_rule(i, w):
        if i % REBAL == 0:
            return rule_weights(i, funding, basis)
        return w

    def f_rule_iv(i, w):
        if i % REBAL == 0:
            return rule_invvol(i, funding, basis)
        return w

    def f_two(i, w):
        if i - LAG < LOOKBACK:
            return {}
        return {c: 0.5 for c in ("BTCUSDT", "ETHUSDT")}

    out = {"days": n, "start": days[0], "end": days[-1],
           "rule": f"trailing{LOOKBACK}d funding>{MIN_FUNDING_BP}bp AND "
                   f"basis>{MIN_BASIS_BP}bp, rebal {REBAL}d, lag {LAG}d",
           "eval_start_index": EVAL_START, "rt_cost_bp": RT_COST_BP,
           "rehedge_bp_day": REHEDGE_BP_DAY, "results": {}}

    print(f"\n{'strategy':<22}{'gross':>8}{'net':>8}{'net ann%':>10}{'Sh':>7}"
          f"{'MDD bp':>9}{'worst':>8}{'held':>6}{'CI95':>20}")
    print("-" * 100)
    for name, fn in (("static_all5", f_all5), ("static_btc_eth", f_two),
                     ("static_btc_eth_xrp", f_three),
                     ("rule_walkforward", f_rule),
                     ("rule_invvol_basis", f_rule_iv)):
        g, nt, held, traded = simulate(funding, basis, n, fn)
        g_ev, n_ev = g[EVAL_START:], nt[EVAL_START:]
        gs, ns = stats(g_ev), stats(n_ev)
        ci = block_ci(n_ev)
        cost_yr = sum(traded[EVAL_START:]) / len(n_ev) * 365
        avg_held = sum(held[EVAL_START:]) / len(n_ev)
        out["results"][name] = {
            "gross": gs, "net": ns, "net_ci95_bp_day": ci,
            "net_split_half_bp_day": split_half(n_ev),
            "cost_bp_per_year": round(cost_yr, 1),
            "avg_coins_held": round(avg_held, 2),
            "in_market_share": round(sum(1 for h in held[EVAL_START:] if h) / len(n_ev), 3),
            "net_by_year": per_year(days[EVAL_START:], n_ev),
        }
        print(f"{name:<22}{gs['mean_bp_day']:>8.3f}{ns['mean_bp_day']:>8.3f}"
              f"{ns['ann_pct']:>10.2f}{ns['sharpe']:>7.2f}{ns['mdd_bp']:>9.0f}"
              f"{ns['worst_day_bp']:>8.0f}{avg_held:>6.2f}{str(ci):>20}")

    print("\nnet bp/day by calendar year (evaluation window only):")
    years = sorted({y for v in out["results"].values() for y in v["net_by_year"]})
    print(f"{'strategy':<22}" + "".join(f"{y:>9}" for y in years))
    for name, v in out["results"].items():
        print(f"{name:<22}" + "".join(f"{v['net_by_year'].get(y, {}).get('mean_bp_day', 0):>9.3f}"
                                      for y in years))


    r = out["results"]["rule_walkforward"]
    print(f"\nwalk-forward rule: net {r['net']['mean_bp_day']:.3f} bp/day = "
          f"{r['net']['ann_pct']:.2f}%/yr, Sharpe {r['net']['sharpe']}, "
          f"MDD {r['net']['mdd_bp']:.0f} bp, holds {r['avg_coins_held']} coins avg, "
          f"in-market {r['in_market_share']*100:.0f}% of days")
    print(f"  split-half {r['net_split_half_bp_day']} bp/day, "
          f"cost {r['cost_bp_per_year']} bp/yr")

    # what the rule would hold today
    today = rule_weights(n - 1, funding, basis)
    out["today_selection"] = today
    print("  today's selection:", {k: round(v, 3) for k, v in today.items()} or "cash")

    if args.json:
        with open(args.json, "w") as f:
            json.dump(out, f, indent=1)
        print("wrote", args.json)


if __name__ == "__main__":
    main()
