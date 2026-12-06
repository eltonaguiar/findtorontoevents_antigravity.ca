#!/usr/bin/env python3
"""Harvest results repro (2026-12-05 harvest).

Re-derives the evidence blocks for the six HRV hub rows:

    HRV-ETF-1, HRV-EQU-1, HRV-COM-1, HRV-FUT-1, HRV-MEM-1, HRV-OPT-1

The evidence lives verbatim in
``scratch/harvest_results_20261205.json`` (the harvest run's output capture).
This script loads that file and prints the evidence blocks used by the hub
rows. The original harvest runner pipeline is not fully preserved; the
per-trade ledger for these rows is not stored in trade_log.csv, so the
headline stats are <uncertain> beyond the captured harvest evidence.
"""
from __future__ import annotations

import json
import os
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HARVEST = os.path.join(REPO, "scratch", "harvest_results_20261205.json")


def main():
    if not os.path.isfile(HARVEST):
        print("<uncertain> harvest results file not found.")
        return 1
    data = json.load(open(HARVEST, encoding="utf-8"))
    results = data.get("results") or []
    print(f"harvest_date: {data.get('harvest_date')}")
    print(f"protocol: {data.get('protocol')}")
    for r in results:
        ev = r.get("evidence") or {}
        print(f"\n{r.get('id')} [{r.get('asset_class')}] {r.get('name')}")
        print(f"  n={ev.get('n')} mean_net={ev.get('mean_net_pct')} "
              f"t={ev.get('t')} pf={ev.get('pf')} win={ev.get('win_pct')}% "
              f"max_dd={ev.get('max_dd_pct')}%")
        print(f"  window: {ev.get('window')}")
    print("\n<uncertain> original harvest runner not fully preserved; per-trade")
    print("ledger not stored in trade_log.csv; stats above are the captured")
    print("harvest evidence blocks, not recomputed from a trade ledger.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
