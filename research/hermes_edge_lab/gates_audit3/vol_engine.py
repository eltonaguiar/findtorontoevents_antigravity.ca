#!/usr/bin/env python3
"""Volatility regime engine (repro stub) — HERMES edge lab, gates audit 3.

Honest implementation record for hub row:

    * HERMES-N09  (EQUITY, 141 closed trades, CANDIDATE)

Rule (as declared in the hub row): Long SPY at the open of the next session
when the VIX close has fallen >= 20% over the trailing N sessions; exit after
a fixed hold (10 sessions). Data: VIX (^VIX) + SPY daily bars, yfinance.

The original engine script was not preserved. The full per-trade ledger
survives in ``docs/strategy_hub/trade_log.csv`` under row_id HERMES-N09. This
stub recomputes the headline statistics from the real ledger; the exact
original entry/exit timing beyond the recorded trades is <uncertain>.
"""
from __future__ import annotations

import csv
import os
import sys

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
TRADE_LOG = os.path.join(REPO, "docs", "strategy_hub", "trade_log.csv")
ROW_ID = "HERMES-N09"


def main():
    print("vol_engine.py repro stub — HERMES-N09")
    net = []
    if os.path.isfile(TRADE_LOG):
        with open(TRADE_LOG, newline="", encoding="utf-8", errors="replace") as fh:
            for rec in csv.DictReader(fh):
                if rec.get("row_id") == ROW_ID:
                    try:
                        net.append(float(rec["net_pct"]))
                    except (TypeError, ValueError):
                        pass
    n = len(net)
    if n == 0:
        print("  <uncertain> no trades in trade_log.csv; cannot re-derive stats.")
        return 1
    mean = sum(net) / n
    var = sum((x - mean) ** 2 for x in net) / max(n - 1, 1)
    sd = var ** 0.5
    t = mean / (sd / (n ** 0.5)) if sd > 0 else 0.0
    gross = sum(x for x in net if x > 0)
    loss = -sum(x for x in net if x < 0)
    pf = gross / loss if loss > 0 else (float("inf") if gross > 0 else 0.0)
    print(f"  ledger trades found: {n}")
    print(f"  mean net %: {mean:.4f}")
    print(f"  t: {t:.2f}")
    print(f"  PF: {pf:.2f}")
    print("\n<uncertain> original engine script not preserved; VIX threshold /")
    print("hold-window logic beyond the recorded trades cannot be re-derived.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
