#!/usr/bin/env python3
"""HERMES new-batch-4 backtests (repro stub).

Honest implementation record for the hub rows:

    * HNB4-FUT-GAP-REV    (FUTURES, 234 closed trades)
    * HNB4-PENNY-DIPBUY   (EQUITY,  347 closed trades)

The original batch-4 engine script was not preserved. Every trade survives in
``docs/strategy_hub/trade_log.csv`` (per-row). This stub documents the rules,
recomputes the headline stats from the real ledger, and marks <uncertain> the
parts that cannot be re-derived.

Rules (as declared in the hub rows):

* HNB4-FUT-GAP-REV - Daily ES=F (e-mini S&P 500 futures): gap =
  open/prev_close - 1; gap > +0.5% -> SHORT at open, exit at close same day;
  gap < -0.5% -> LONG at open, exit at close same day. 20 bps round trip.
* HNB4-PENNY-DIPBUY - Universe data/penny_universe_expanded.json (129 symbols).
  Signal: volume > 5x prior-20-session average and price pullback -> buy the
  dip, hold 10 sessions. 20 bps round trip.
"""
from __future__ import annotations

import csv
import os
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TRADE_LOG = os.path.join(REPO, "docs", "strategy_hub", "trade_log.csv")

ROWS = {
    "HNB4-FUT-GAP-REV": {
        "asset_class": "FUTURES",
        "rule": "ES=F gap > +-0.5% fade at open, exit at close",
    },
    "HNB4-PENNY-DIPBUY": {
        "asset_class": "EQUITY",
        "rule": "penny universe volume spike + pullback, 10d hold",
    },
}


def _load_trades(row_id):
    net = []
    if not os.path.isfile(TRADE_LOG):
        return net
    with open(TRADE_LOG, newline="", encoding="utf-8", errors="replace") as fh:
        for rec in csv.DictReader(fh):
            if rec.get("row_id") == row_id:
                try:
                    net.append(float(rec["net_pct"]))
                except (TypeError, ValueError):
                    pass
    return net


def _stats(net):
    n = len(net)
    if n == 0:
        return 0, 0.0, 0.0, 0.0
    mean = sum(net) / n
    var = sum((x - mean) ** 2 for x in net) / max(n - 1, 1)
    sd = var ** 0.5
    t = mean / (sd / (n ** 0.5)) if sd > 0 else 0.0
    gross = sum(x for x in net if x > 0)
    loss = -sum(x for x in net if x < 0)
    pf = gross / loss if loss > 0 else (float("inf") if gross > 0 else 0.0)
    return n, mean, t, pf


def main():
    print("HERMES new-batch-4 repro stub (statistics recomputed from trade_log.csv)")
    for row_id, meta in ROWS.items():
        net = _load_trades(row_id)
        n, mean, t, pf = _stats(net)
        print(f"\n{row_id} [{meta['asset_class']}] {meta['rule']}")
        print(f"  ledger trades found: {n}")
        print(f"  mean net %: {mean:.4f}")
        print(f"  t: {t:.2f}")
        print(f"  PF: {pf:.2f}")
        if n == 0:
            print("  <uncertain> no rows in trade_log.csv; cannot re-derive stats.")
    print("\n<uncertain> original engine script not preserved; entry/exit timing")
    print("beyond the recorded trades cannot be re-derived.")


if __name__ == "__main__":
    sys.exit(main())
