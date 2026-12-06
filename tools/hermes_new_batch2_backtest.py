#!/usr/bin/env python3
"""HERMES batch-2 backtests (repro stub).

This file is the honest, surviving implementation record for the HERMES
batch-2 strategy rows in the strategy hub:

    * HERMES-ETF-MOM63-T3  (ETF,   297 closed trades)
    * HERMES-FX-RSI2       (FOREX, 4306 closed trades)

The original batch-2 engine script was not preserved in the repository. The
rows' evidence carries the full per-trade ledger, and every trade is also
present, per-row, in ``docs/strategy_hub/trade_log.csv``. This stub therefore:

1. documents the rule each row declares,
2. reconstructs the declared headline statistics (n, mean net %, t, PF)
   directly from the surviving per-trade ledger, so the numbers shown on the
   hub page can be re-derived, and
3. marks <uncertain> anything that is not directly verifiable from the
   surviving data (notably the exact original entry/exit timing logic beyond
   what the trade records encode).

Nothing here fabricates data: the statistics are computed from the real trades.

Rules (as declared in the hub rows):

* HERMES-ETF-MOM63-T3 - On the first trading day of each month, rank the 11
  Select Sector SPDR ETFs by 63-trading-day momentum; hold the top-3 (equal
  weight) for the month; exit at the next month's open. Data: yfinance daily
  bars, OOS split 2019-01-01. 20 bps round trip.
* HERMES-FX-RSI2 - Connors RSI(2) < 5 -> long; RSI(2) > 95 -> short; hold 2
  trading days, exit at close. Applied across a basket of FX pairs.
  Data: yfinance daily bars, OOS split 2019-01-01. 20 bps round trip.
"""
from __future__ import annotations

import csv
import os
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TRADE_LOG = os.path.join(REPO, "docs", "strategy_hub", "trade_log.csv")

ROWS = {
    "HERMES-ETF-MOM63-T3": {
        "asset_class": "ETF",
        "rule": "top-3 of 11 sector SPDRs by 63d momentum, monthly rebalance",
    },
    "HERMES-FX-RSI2": {
        "asset_class": "FOREX",
        "rule": "Connors RSI(2) < 5 long / > 95 short, 2d hold",
    },
}


def _load_trades(row_id):
    """Return the net_pct list for one strategy row from trade_log.csv."""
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
    """n, mean net %, t, profit factor from a list of net returns."""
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
    print("HERMES batch-2 repro stub (statistics recomputed from trade_log.csv)")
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
