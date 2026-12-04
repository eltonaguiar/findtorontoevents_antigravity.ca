#!/usr/bin/env python3
"""Decompose one family's trades, so "PF 2.4 at a 24% win rate" is read correctly.

A trend rule can post PF 2.4 while two thirds of its trades lose: the payoff ratio is
~8:1 and the equity curve spends years underwater. The aggregate PF hides that, so this
tool prints the shape (payoff ratio, median trade, PF without the best 1/3/5 trades,
longest losing streak, maximum drawdown, holding time) and applies a tradeability rule.

The rule was fixed BEFORE the numbers were looked at:

  1. PF >= 1.5 and PF excluding the best 3 trades >= 1.2  (not one trade's luck)
  2. max drawdown at full size must be <= 25% of the account; otherwise the maximum
     size is 25/max_dd and the row is an overlay, not a standalone book
  3. forward closed trades >= 30 (the hub's INSUFFICIENT_N floor)

It is tradeable as a standalone book only if all three hold; the JSON records exactly
which one failed, so the verdict is not a matter of taste.

Run:
  python3 tools/hub_trade_shape.py --family trend_vol --sma 100 --vol-pct 100
  python3 tools/hub_trade_shape.py --family z_fade --lookback 200 --threshold 1.0
"""
import argparse
import json
import os
import sys
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import pandas as pd  # noqa: E402

from hub_variation_lab import (COST_BPS, FUT_COST_BPS, FUT_SYMBOLS, SYMBOLS,  # noqa: E402
                               fetch, metrics, trend_vol, z_fade)

FORWARD_AFTER = "2026-10-20"
MIN_PF, MIN_PF_TAIL, DD_BUDGET_PCT, MIN_FORWARD_N = 1.5, 1.2, 25.0, 30


def _pf(xs):
    gain = sum(x for x in xs if x > 0)
    loss = abs(sum(x for x in xs if x <= 0))
    return round(gain / loss, 2) if loss else None


def _pf_without(nets, k):
    return _pf(sorted(nets, reverse=True)[k:])


def _longest_streak(nets):
    """Longest run of consecutive losers, and what that run cost cumulatively."""
    run = best = 0
    cost = best_cost = 0.0
    for x in nets:
        if x <= 0:
            run += 1
            cost += x
            if cost < best_cost or run == 1:
                if run > best:
                    best, best_cost = run, cost
        else:
            run, cost = 0, 0.0
    return best, round(best_cost, 2)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--family", choices=("trend_vol", "z_fade"), required=True)
    ap.add_argument("--sma", type=int, default=100)
    ap.add_argument("--vol-pct", type=int, default=100)
    ap.add_argument("--lookback", type=int, default=200)
    ap.add_argument("--threshold", type=float, default=1.0)
    ap.add_argument("--start", default="2019-01-01")
    ap.add_argument("--cache", default="/tmp/hub_var_cache")
    ap.add_argument("--out", default=os.path.join(ROOT, "docs", "strategy_hub",
                                                 "trade_shape.json"))
    args = ap.parse_args()

    if args.family == "trend_vol":
        syms, cost = FUT_SYMBOLS, FUT_COST_BPS
        label = "trend_vol sma %d, %s (FU-06 lineage)" % (
            args.sma, "no volatility cap" if args.vol_pct >= 100
            else "vol below the %dth pct" % args.vol_pct)
    else:
        syms, cost = SYMBOLS, COST_BPS
        label = "z_fade lb %d th %s (HERMES-02 lineage)" % (args.lookback, args.threshold)

    trades = []
    for sym in syms:
        try:
            df = fetch(sym, args.start, args.cache)
        except Exception as e:
            print("FETCH FAILED", sym, e)
            continue
        if args.family == "trend_vol":
            rows = trend_vol(df, args.sma, args.vol_pct, cost)
        else:
            rows = z_fade(df, args.lookback, args.threshold, cost)
        for t in rows:
            trades.append(dict(t, symbol=sym))
    if not trades:
        raise SystemExit("no trades produced - refusing to write an empty shape")

    nets = [t["net_pct"] for t in trades]
    m = metrics(trades)
    wins = [x for x in nets if x > 0]
    losses = [x for x in nets if x <= 0]
    gross = sum(wins)
    pf = _pf(nets)
    top = sorted(nets, reverse=True)
    per_sym = {}
    for t in trades:
        per_sym.setdefault(t["symbol"], []).append(t["net_pct"])
    per_symbol = {s: {"n": len(v), "net_sum_pct": round(sum(v), 1),
                      "pf": _pf(v),
                      "longest_streak": _longest_streak(v)[0]}
                  for s, v in sorted(per_sym.items())}
    streak = max(_longest_streak(v) for v in per_sym.values())
    holds = [(pd.Timestamp(t["exit_ts"]) - pd.Timestamp(t["entry_ts"])).days
             for t in trades]
    fwd_n = sum(1 for t in trades if pd.Timestamp(t["entry_ts"]) > pd.Timestamp(FORWARD_AFTER))
    mdd = abs(m.get("max_dd_pct") or 0.0)
    size = round(min(1.0, DD_BUDGET_PCT / mdd), 2) if mdd else 1.0

    fails = []
    if not (pf and pf >= MIN_PF):
        fails.append("PF %s < %.1f" % (pf, MIN_PF))
    pfb3 = _pf_without(nets, 3)
    if not (pfb3 and pfb3 >= MIN_PF_TAIL):
        fails.append("PF without the best 3 trades %s < %.1f" % (pfb3, MIN_PF_TAIL))
    if mdd > DD_BUDGET_PCT:
        fails.append("max drawdown %.1f%% at full size exceeds the %.0f%% budget, so the "
                     "maximum size is %.2fx" % (-mdd, DD_BUDGET_PCT, size))
    if fwd_n < MIN_FORWARD_N:
        fails.append("forward closed trades %d < %d" % (fwd_n, MIN_FORWARD_N))
    tradeable = not fails

    shape = {
        "n": m.get("n"), "win_pct": m.get("win_pct"),
        "avg_win_pct": round(sum(wins) / len(wins), 2) if wins else None,
        "avg_loss_pct": round(sum(losses) / len(losses), 2) if losses else None,
        "payoff_ratio": round((sum(wins) / len(wins)) / abs(sum(losses) / len(losses)), 1)
                        if wins and losses else None,
        "pf": pf, "mean_net_pct": m.get("mean_net_pct"),
        "median_net_pct": (round(sorted(nets)[len(nets) // 2], 3) if nets else None),
        "pf_without_best_1": _pf_without(nets, 1),
        "pf_without_best_3": pfb3, "pf_without_best_5": _pf_without(nets, 5),
        "top5_share_of_profit_pct": round(100.0 * sum(top[:5]) / gross, 1) if gross else None,
        "max_dd_pct": m.get("max_dd_pct"),
        "longest_loss_streak": streak[0], "longest_streak_pct": streak[1],
        "mean_hold_days": round(sum(holds) / len(holds), 1) if holds else None,
        "forward_closed": fwd_n,
        "per_symbol": per_symbol,
    }
    out = {
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "schema": "strategy-hub-trade-shape/v1",
        "family": args.family, "label": label,
        "params": {"sma": args.sma, "vol_pct": args.vol_pct,
                   "lookback": args.lookback, "threshold": args.threshold},
        "universe": sorted(per_sym), "cost_bps_rt": cost,
        "shape": shape,
        "rules": ["PF >= %.1f and PF without the best 3 trades >= %.1f"
                  % (MIN_PF, MIN_PF_TAIL),
                  "max drawdown at full size <= %.0f%% of the account, else the size is "
                  "%.0f/max_dd" % (DD_BUDGET_PCT, DD_BUDGET_PCT),
                  "forward closed trades >= %d" % MIN_FORWARD_N],
        "verdict": {
            "standalone_tradeable": tradeable,
            "max_size": size,
            "headline": ("not tradeable as a standalone book - overlay only" if not tradeable
                         else "clears the pretrade rule set"),
            "reasons": fails or ["all three rules hold"],
        },
    }
    tmp = args.out + ".tmp"
    with open(tmp, "w") as fh:
        json.dump(out, fh, indent=1)
    os.replace(tmp, args.out)
    print("%s: n=%d WR=%.1f%% payoff=%.1fx PF=%s (%.2f without best 3) maxDD=%s "
          "streak=%d (%+.1f%%) fwd=%d -> %s"
          % (label, shape["n"], shape["win_pct"] or 0, shape["payoff_ratio"] or 0,
             shape["pf"], shape["pf_without_best_3"] or 0, shape["max_dd_pct"],
             shape["longest_loss_streak"], shape["longest_streak_pct"],
             shape["forward_closed"], out["verdict"]["headline"]))
    print("wrote", args.out)


if __name__ == "__main__":
    main()
