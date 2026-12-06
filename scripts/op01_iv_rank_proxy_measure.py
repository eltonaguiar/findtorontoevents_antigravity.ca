#!/usr/bin/env python3
"""OP-01/OP-02 IV-rank proxy measurement (repro stub).

Honest implementation record for hub rows:

    * OP-01-PROXY  (OPTIONS, 138 closed trades, ELIMINATED)
    * OP-02-PROXY  (OPTIONS,  15 closed trades, OBSERVE)

Rules (as declared in the hub rows):

* OP-01-PROXY - IV rank < 20 -> long vol (straddle proxy: VXX long).
* OP-02-PROXY - IV rank > 80 and no event -> short vol (strangle proxy:
  VXX short).

The original measurement script was not preserved. The full per-trade ledger
survives in ``docs/strategy_hub/trade_log.csv`` under the row ids. This stub
recomputes the headline statistics from the real ledger; the IV-rank data feed
and exact timing beyond the recorded trades are <uncertain>.
"""
from __future__ import annotations

import csv
import os
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TRADE_LOG = os.path.join(REPO, "docs", "strategy_hub", "trade_log.csv")
ROWS = ["OP-01-PROXY", "OP-02-PROXY"]


def main():
    print("op01_iv_rank_proxy_measure.py repro stub")
    for row_id in ROWS:
        net = []
        if os.path.isfile(TRADE_LOG):
            with open(TRADE_LOG, newline="", encoding="utf-8", errors="replace") as fh:
                for rec in csv.DictReader(fh):
                    if rec.get("row_id") == row_id:
                        try:
                            net.append(float(rec["net_pct"]))
                        except (TypeError, ValueError):
                            pass
        n = len(net)
        if n == 0:
            print(f"  {row_id}: <uncertain> no trades in trade_log.csv.")
            continue
        mean = sum(net) / n
        var = sum((x - mean) ** 2 for x in net) / max(n - 1, 1)
        sd = var ** 0.5
        t = mean / (sd / (n ** 0.5)) if sd > 0 else 0.0
        gross = sum(x for x in net if x > 0)
        loss = -sum(x for x in net if x < 0)
        pf = gross / loss if loss > 0 else (float("inf") if gross > 0 else 0.0)
        print(f"  {row_id}: n={n} mean_net={mean:.4f} t={t:.2f} PF={pf:.2f}")
    print("\n<uncertain> original script not preserved; IV-rank feed and entry/exit")
    print("timing beyond the recorded trades cannot be re-derived.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
