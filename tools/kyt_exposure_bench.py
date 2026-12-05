#!/usr/bin/env python3
"""Exposure-matched benchmark for the KYT-* crypto breakout rows.

The KYT rows (keltner / donchian20 / bb_break / vol_break on BTC-ETH-SOL) claim a
Calmar win: 1.10-1.35 against 0.85 for buy-and-hold, while giving up most of the
CAGR. Calmar is scale-invariant, so a rule that is only in the market a third of
the time earns about a third of the return with about a third of the drawdown and
can therefore lift Calmar *with no timing skill at all*. This tool asks the
question directly instead of arguing about it:

  1. rebuild the strategy's daily position grid from its own trades;
  2. measure exposure = share of calendar days in the market;
  3. compare against three references:
       (a) buy-and-hold of the same symbols,
       (b) a random in/out grid with the SAME exposure and the same number and
           length of blocks (Monte Carlo null, so "was it lucky about *when*?"),
       (c) a trivial 200d-SMA trend filter at whatever exposure it runs.
  4. report the percentile of the strategy's Calmar inside the null.

If the strategy's Calmar sits inside the random-time distribution, the Calmar
"edge" is exposure, not timing, and the row should not be read as skill.

Honesty rails: identical trade construction to tools/ta_candle_sweep.py (imported,
not re-implemented), 20 bps round-trip cost charged on the entry day, daily
mark-to-market equity, 365.25-day years, daily max drawdown. The SMA comparator
pays no cost on purpose, which flatters the comparator and so is conservative for
the strategy's claim. PAPER ONLY - a measurement tool, not a signal.

    python3 tools/kyt_exposure_bench.py [--draws 1000] [--json reports/...json]
"""
from __future__ import annotations

import argparse
import json
import os
import sys

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))

import ta_candle_sweep as sweep  # noqa: E402  (same loader/indicators/backtest)

SYMS = ["BTC-USD", "ETH-USD", "SOL-USD"]
RULES = ["keltner_up_h10", "donchian20_h10", "bb_break_up_h10", "vol_break_h10"]
COST = sweep.COST["CRYPTO"] / 10000.0  # 20 bps round trip, fraction
DRAWS = 1000
SEED = 20261204


def position_grid(d, trades):
    """Daily 0/1 in-market grid implied by the trade list (entry day .. exit day)."""
    idx = {ts: i for i, ts in enumerate(str(t.date()) for t in d.index)}
    pos = np.zeros(len(d), dtype=bool)
    entry_days = []
    for t in trades:
        i, j = idx[t["entry_ts"]], idx[t["exit_ts"]]
        pos[i:j + 1] = True
        entry_days.append(i)
    return pos, entry_days


def daily_metrics(pos, r, entry_days=None, cost=0.0, index=None):
    """CAGR / maxDD / Calmar of a daily-marked position grid."""
    x = r * pos
    if cost and entry_days:
        x = x.copy()
        for i in entry_days:
            x[i] -= cost
    eq = np.cumprod(1.0 + x)
    if index is not None and len(index) > 1:
        years = max((index[-1] - index[0]).days / 365.25, 1e-9)
    else:
        years = max(len(x) / 365.25, 1e-9)
    total = float(eq[-1]) - 1.0 if len(eq) else 0.0
    cagr = (1.0 + total) ** (1.0 / years) - 1.0 if total > -1 else -1.0
    peak = np.maximum.accumulate(eq)
    mdd = float(np.min(eq / peak - 1.0)) if len(eq) else 0.0
    return {
        "exposure": round(float(pos.mean()), 4),
        "total_pct": round(total * 100.0, 2),
        "cagr_pct": round(cagr * 100.0, 2),
        "maxdd_pct": round(mdd * 100.0, 2),
        "calmar": round(cagr / abs(mdd), 3) if mdd < 0 else None,
    }


# The null is a joint circular time shift of all three position grids by the same
# offset. Shifting every symbol together keeps the per-symbol exposure exact, keeps
# the cross-symbol co-movement the real rule has (crypto legs fire on the same days,
# so an independent draw per symbol would inflate the union to ~1-(1-e)^3), and keeps
# each block's length. It answers exactly one question: was this the right *when*?


def pct_rank(null, value):
    null = np.asarray([v for v in null if v is not None], float)
    if not len(null) or value is None:
        return None, None
    return round(float((null >= value).mean()), 4), round(float(np.median(null)), 3)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--draws", type=int, default=DRAWS)
    today = pd.Timestamp.now(tz="UTC").date()
    ap.add_argument("--json", default=os.path.join(
        ROOT, "reports", "kyt_exposure_bench_%s.json" % today))
    ap.add_argument("--md", default=os.path.join(
        ROOT, "reports", "kyt_exposure_bench_%s.md" % today))
    a = ap.parse_args()

    specs = {s[0]: s for s in sweep.rule_specs()}
    rng = np.random.default_rng(SEED)

    raw = {s: sweep.load(s) for s in SYMS}
    # one calendar for every leg: the intersection, so per-symbol and portfolio
    # rows are measured over the same window (SOL only starts in 2020).
    common = raw[SYMS[0]].index
    for s in SYMS[1:]:
        common = common.intersection(raw[s].index)
    frames, rets = {}, {}
    for s in SYMS:
        d = raw[s].reindex(common)
        frames[s] = d
        rets[s] = d["close"].pct_change().fillna(0.0).values
    index = common

    out = {"generated_at": pd.Timestamp.now(tz="UTC").isoformat(), "symbols": SYMS,
           "window": [str(common[0].date()), str(common[-1].date())],
           "cost_bps_rt": sweep.COST["CRYPTO"], "draws": a.draws, "seed": SEED,
           "note": "PAPER ONLY. Exposure-matched null: random in/out grid with the "
                   "strategy's own block lengths. Calmar is scale-invariant, so the "
                   "comparison that matters is timing vs random timing at equal exposure.",
           "rules": []}

    # buy-and-hold references
    bh_single = {s: daily_metrics(np.ones(len(frames[s]), bool), rets[s], index=frames[s].index)
                 for s in SYMS}
    bh_port_r = np.mean([rets[s] for s in SYMS], axis=0)
    bh_port = daily_metrics(np.ones(len(bh_port_r), bool), bh_port_r, index=index)
    out["buy_and_hold"] = {"single": bh_single, "portfolio_equal_weight": bh_port}

    print("buy-and-hold (daily MTM, no cost):")
    for s in SYMS:
        m = bh_single[s]
        print("  %-8s CAGR=%6.1f%%  maxDD=%6.1f%%  Calmar=%s"
              % (s, m["cagr_pct"], m["maxdd_pct"], m["calmar"]))
    print("  %-8s CAGR=%6.1f%%  maxDD=%6.1f%%  Calmar=%s"
          % ("EW port", bh_port["cagr_pct"], bh_port["maxdd_pct"], bh_port["calmar"]))

    for name in RULES:
        if name not in specs:
            print("skip unknown rule", name)
            continue
        _, sig, direction, hold, stop = specs[name]
        per_sym, grids, entries = {}, {}, {}
        for s in SYMS:
            d, x = frames[s], sweep.indicators(frames[s])
            trades = sweep.backtest(d, x, sig, direction, hold, stop,
                                    sweep.COST["CRYPTO"], s)
            pos, ent = position_grid(d, trades)
            grids[s], entries[s] = pos, ent
            per_sym[s] = dict(daily_metrics(pos, rets[s], ent, COST, d.index),
                              n_trades=len(trades))

        # equal-weight portfolio: each symbol contributes 1/3 while in market
        port_r = np.mean([rets[s] * grids[s] for s in SYMS], axis=0)
        ppos = np.any([grids[s] for s in SYMS], axis=0)
        port = daily_metrics(ppos, np.where(ppos, port_r, 0.0), None, 0.0, index)
        port["cost_note"] = "portfolio leg is gross of cost (costs are in per-symbol rows)"
        port["n_trades"] = int(sum(len(entries[s]) for s in SYMS))

        # SMA200 comparator, equal weight, no cost (flatters the comparator)
        sma_pos, sma_parts = {}, []
        for s in SYMS:
            d = frames[s]
            sma = d["close"].rolling(200).mean()
            p = (d["close"] > sma).shift(1).fillna(False).values.astype(bool)
            sma_pos[s] = p
            sma_parts.append(rets[s] * p)
        sma_r = np.mean(sma_parts, axis=0)
        sma_any = np.any([sma_pos[s] for s in SYMS], axis=0)
        sma = daily_metrics(sma_any, np.where(sma_any, sma_r, 0.0), None, 0.0, index)
        sma["cost_note"] = "no cost charged (flatters the comparator)"

        # Monte Carlo: joint circular shift of all legs -> exact exposure, same when
        n = len(index)
        null_calmar, null_cagr, null_expo = [], [], []
        for _ in range(a.draws):
            k = int(rng.integers(1, n))
            rands = {s: np.roll(grids[s], k) for s in SYMS}
            rr = np.mean([rets[s] * rands[s] for s in SYMS], axis=0)
            any_r = np.any([rands[s] for s in SYMS], axis=0)
            m = daily_metrics(any_r, np.where(any_r, rr, 0.0), None, 0.0, index)
            null_calmar.append(m["calmar"])
            null_cagr.append(m["cagr_pct"])
            null_expo.append(m["exposure"])

        p_cal, med_cal = pct_rank(null_calmar, port["calmar"])
        p_cagr, med_cagr = pct_rank(null_cagr, port["cagr_pct"])
        sma_cal = sma["calmar"]
        if p_cal is None or port["calmar"] is None:
            verdict = "NO_DATA"
        elif sma_cal is not None and port["calmar"] <= sma_cal:
            verdict = "NO_GAIN_OVER_SMA"   # the dumbest trend filter already matches it
        elif p_cal <= 0.05 and p_cagr is not None and p_cagr <= 0.05:
            verdict = "TIMING"            # beats time-shifted placement on Calmar AND CAGR
        elif p_cal >= 0.10:
            verdict = "EXPOSURE"          # no better than holding the same days at random
        else:
            verdict = "WEAK"

        row = {"rule": name, "hold": hold, "stop_atr": stop,
               "per_symbol": per_sym, "portfolio": port,
               "sma200_comparator": sma,
               "null": {"draws": a.draws, "median_calmar": med_cal,
                        "median_cagr_pct": med_cagr,
                        "median_exposure": round(float(np.median(null_expo)), 4),
                        "p_calmar_ge": p_cal, "p_cagr_ge": p_cagr},
               "verdict": verdict}
        out["rules"].append(row)

        print("\n%s (hold=%d, stop=%.1fxATR, n=%d trades)"
              % (name, hold, stop, port["n_trades"]))
        print("  strategy  exposure=%5.1f%%  CAGR=%6.1f%%  maxDD=%6.1f%%  Calmar=%s"
              % (port["exposure"] * 100, port["cagr_pct"], port["maxdd_pct"], port["calmar"]))
        print("  shifted MC exposure=%5.1f%%  median CAGR=%6.1f%%  median Calmar=%s  (p_calmar=%s p_cagr=%s)"
              % (np.median(null_expo) * 100, med_cagr if med_cagr is not None else 0,
                 med_cal, p_cal, p_cagr))
        print("  SMA200    exposure=%5.1f%%  CAGR=%6.1f%%  maxDD=%6.1f%%  Calmar=%s"
              % (sma["exposure"] * 100, sma["cagr_pct"], sma["maxdd_pct"], sma["calmar"]))
        print("  BH        exposure=100.0%%  CAGR=%6.1f%%  maxDD=%6.1f%%  Calmar=%s"
              % (bh_port["cagr_pct"], bh_port["maxdd_pct"], bh_port["calmar"]))
        print("  VERDICT   %s" % verdict)

    os.makedirs(os.path.dirname(a.json), exist_ok=True)
    with open(a.json, "w") as f:
        json.dump(out, f, indent=1)
    write_md(out, a.md)
    print("\nwrote %s\nwrote %s" % (os.path.relpath(a.json, ROOT), os.path.relpath(a.md, ROOT)))
    return 0


def write_md(out, path):
    bh = out["buy_and_hold"]["portfolio_equal_weight"]
    L = ["# KYT exposure-matched benchmark", "",
         "Generated %s. Window %s..%s (common calendar of all three symbols). PAPER ONLY."
         % (out["generated_at"], out["window"][0], out["window"][1]), "",
         "Calmar is scale-invariant: a rule that is in the market a third of the time "
         "earns roughly a third of the return with roughly a third of the drawdown, so "
         "it can beat buy-and-hold's Calmar without any timing skill. The question is "
         "therefore not \"is Calmar higher?\" but \"does the rule beat the same position "
         "grid shifted to random dates?\" (joint circular shift: exact exposure, same "
         "block lengths, same cross-symbol co-movement).", "",
         "Buy-and-hold equal weight: CAGR %.1f%%, maxDD %.1f%%, Calmar %s."
         % (bh["cagr_pct"], bh["maxdd_pct"], bh["calmar"]), "",
         "| rule | exposure | CAGR | maxDD | Calmar | shifted median Calmar | p(Calmar) | p(CAGR) | SMA200 Calmar | verdict |",
         "|---|---|---|---|---|---|---|---|---|---|"]
    for r in out["rules"]:
        p, n, s = r["portfolio"], r["null"], r["sma200_comparator"]
        L.append("| %s | %.0f%% | %.1f%% | %.1f%% | %s | %s | %s | %s | %s | **%s** |"
                 % (r["rule"], p["exposure"] * 100, p["cagr_pct"], p["maxdd_pct"], p["calmar"],
                    n["median_calmar"], n["p_calmar_ge"], n["p_cagr_ge"], s["calmar"],
                    r["verdict"]))
    L += ["", "Verdict key: TIMING = beats the time-shifted null on both Calmar and CAGR at "
              "p<=0.05; EXPOSURE = holds the same days at random just as well (p>=0.10); "
              "NO_GAIN_OVER_SMA = the trivial 200d-SMA filter's Calmar already matches it; "
              "WEAK = neither.", "",
          "The portfolio leg is gross of cost; per-symbol rows in the JSON charge the 20 bps "
          "round trip. The SMA200 comparator is also gross of cost, which flatters it.", ""]
    with open(path, "w") as f:
        f.write("\n".join(L))


if __name__ == "__main__":
    sys.exit(main())
