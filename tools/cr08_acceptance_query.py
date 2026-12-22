#!/usr/bin/env python3
"""Acceptance query for the CR-08 "lost trades" question.

The panel-freshness gate compares max(exit_ts) between two builds of the hub. On 2026-12-22 it
flagged CR-08/BTCUSDT with "latest_exit 2026-12-08 -> 2026-11-24 (n 21 -> 217)" and the workflow
was allowed through by an allowance naming the truncated funding cache. A green run does not
prove the trades came back, so this script answers the only question that matters, against the
trade ledger itself:

    how many CR-08 trades close inside the disputed window, and where does the ledger end?

Exit codes: 0 = window has trades (nothing lost), 3 = window is empty (expected when the
upstream archive ends at the last complete month), 2 = could not evaluate.

Usage
  python tools/cr08_acceptance_query.py
  python tools/cr08_acceptance_query.py --strategy CR-08 --symbol BTCUSDT \
      --window 2026-11-25:2026-12-08 --trades docs/strategy_hub/all_trades.json
"""
from __future__ import annotations

import argparse
import json
import os
import sys


def load_rows(path: str) -> list[dict]:
    with open(path, encoding="utf-8") as fh:
        data = json.load(fh)
    if isinstance(data, dict):
        for key in ("trades", "rows", "data"):
            if isinstance(data.get(key), list):
                return data[key]
        raise SystemExit(f"ERROR: no trade list found in {path} (keys: {list(data)[:8]})")
    if isinstance(data, list):
        return data
    raise SystemExit(f"ERROR: unsupported JSON shape in {path}: {type(data).__name__}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--trades", default="docs/strategy_hub/all_trades.json")
    ap.add_argument("--strategy", default="CR-08")
    ap.add_argument("--symbol", default="BTCUSDT")
    ap.add_argument("--window", default="2026-11-25:2026-12-08",
                    help="inclusive-exclusive date range to interrogate, YYYY-MM-DD:YYYY-MM-DD")
    ap.add_argument("--fail-if-empty", action="store_true",
                    help="exit 1 (not 3) when the window is empty - use once an upstream source "
                         "is supposed to cover the current partial month")
    a = ap.parse_args()

    if not os.path.exists(a.trades):
        print(f"ERROR: trades file not found: {a.trades}", file=sys.stderr)
        return 2
    try:
        lo, hi = a.window.split(":", 1)
    except ValueError:
        print("ERROR: --window must be START:END", file=sys.stderr)
        return 2

    rows = load_rows(a.trades)
    mine = [r for r in rows
            if str(r.get("strategy_id", r.get("row", ""))) == a.strategy
            and str(r.get("symbol", "")) == a.symbol]
    if not mine:
        print(f"ERROR: no rows for {a.strategy}/{a.symbol} in {a.trades}", file=sys.stderr)
        return 2

    exits = sorted(str(r.get("exit_ts", ""))[:10] for r in mine if r.get("exit_ts"))
    in_window = [e for e in exits if lo <= e < hi]

    print(f"ledger: {a.trades}")
    print(f"row:    {a.strategy}/{a.symbol}")
    print(f"trades: {len(mine)}")
    print(f"exits:  {exits[0]} .. {exits[-1]}")
    print(f"window: [{lo}, {hi})  ->  {len(in_window)} trade(s)")
    if in_window:
        print("sample:", ", ".join(in_window[:10]))
        print("VERDICT: trades exist in the disputed window - the ledger is NOT missing them.")
        return 0

    print(f"VERDICT: the ledger holds no {a.strategy}/{a.symbol} trade closing in the window.")
    print("         That is consistent with an upstream archive that ends at the last COMPLETE")
    print("         month: the window is the still-incomplete current month, not a lost history.")
    print("         Acceptance for 'restoring' them is a source that covers the partial month;")
    print("         re-running the regen cannot manufacture them.")
    return 1 if a.fail_if_empty else 3


if __name__ == "__main__":
    sys.exit(main())
