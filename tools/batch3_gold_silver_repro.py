#!/usr/bin/env python3
"""Batch-3 gold/silver ratio mean-reversion repro (ledger loader).

Re-derives the headline statistics for hub rows:

    * COMMODITY-GOLD-SILVER-Z60-MR  (COMMODITY, 136 closed trades, ELIMINATED)

The row's evidence is stored in the surviving trade ledger
``docs/strategy_hub/trade_ledgers/hermes-new-batch3-gold-silver.json``. This
script loads that ledger and recomputes n / mean net % / t / PF from the real
trades. The original backtest engine is not preserved; the entry/exit details
beyond the recorded trades are <uncertain>.
"""
from __future__ import annotations

import json
import os
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LEDGER = os.path.join(
    REPO, "docs", "strategy_hub", "trade_ledgers",
    "hermes-new-batch3-gold-silver.json",
)


def main():
    if not os.path.isfile(LEDGER):
        print("<uncertain> ledger not found; cannot re-derive stats.")
        return 1
    data = json.load(open(LEDGER, encoding="utf-8"))
    trades = data.get("trades") or []
    net = [t["net_pct"] for t in trades if t.get("net_pct") is not None]
    n = len(net)
    if n == 0:
        print("<uncertain> no trades in ledger.")
        return 1
    mean = sum(net) / n
    var = sum((x - mean) ** 2 for x in net) / max(n - 1, 1)
    sd = var ** 0.5
    t = mean / (sd / (n ** 0.5)) if sd > 0 else 0.0
    gross = sum(x for x in net if x > 0)
    loss = -sum(x for x in net if x < 0)
    pf = gross / loss if loss > 0 else (float("inf") if gross > 0 else 0.0)
    print(f"strategy_id: {data.get('strategy_id')}")
    print(f"generated_at: {data.get('generated_at')}")
    print(f"n={n} mean_net={mean:.4f} t={t:.2f} PF={pf:.2f}")
    print("\n<uncertain> original backtest engine not preserved; entry/exit")
    print("timing beyond the recorded trades cannot be re-derived.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
