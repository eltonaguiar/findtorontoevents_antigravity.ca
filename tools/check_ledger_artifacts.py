#!/usr/bin/env python3
"""Prove the published flat ledger belongs to the hub it ships with.

The strategy hub publishes two surfaces from ONE set of rows: `strategies_hub.json`
(per-row evidence, including `evidence.trades[]`) and the flat exports
`all_trades.csv`, `all_trades.json` and `trade_log.csv`. They are written together by
`tools/strategy_hub.py`, but only the hub was in the exploration workflow's commit
file list, so the exports froze at whatever commit last happened to stage them.

Measured 2026-12-09 on origin/main: hub generated_at 2026-12-09T07:54:14Z carried
106,790 fills with 5 multi-leg blocks and 835 leg-priced fills, while the committed
`docs/strategy_hub/all_trades.csv` (from 06:14Z, a run that staged it by accident)
carried 106,790 rows but only 760 `legs_px` cells — HERMES-CRYPTO-ETHBTC-RATIO-MR's
75 fills published every leg price in the hub and nothing in the ledger. Row counts
agreed, so no count-based audit could see it.

This check is content-based:
  1. Total CSV rows == total embedded `evidence.trades[]` across the hub.
  2. Per-strategy row counts agree for every row that embeds trades.
  3. Every fill whose hub record carries a list `legs` has a non-empty `legs_px`
     cell (a string `legs` is a descriptive label, not per-leg prices — ignored).
  4. No CSV row names a strategy_id the hub does not have.

Exit 1 naming the offending rows. A stale-but-plausible ledger is the defect this
tool exists to catch; it is meant to run in the same step that decides the commit.
"""
from __future__ import annotations

import argparse
import collections
import csv
import json
import sys


def load_hub_counts(path):
    with open(path, encoding="utf-8") as fh:
        hub = json.load(fh)
    rows = hub.get("strategies") or []
    counts = {}
    leg_counts = {}
    for r in rows:
        sid = r.get("id")
        trades = (r.get("evidence") or {}).get("trades") or []
        counts[sid] = len(trades)
        leg_counts[sid] = sum(1 for t in trades
                             if isinstance(t, dict) and isinstance(t.get("legs"), list) and t.get("legs"))
    return hub, counts, leg_counts


def load_csv_counts(path):
    counts = collections.Counter()
    leg_counts = collections.Counter()
    with open(path, encoding="utf-8", newline="") as fh:
        rd = csv.DictReader(fh)
        if not rd.fieldnames or "strategy_id" not in rd.fieldnames:
            raise SystemExit("%s: missing strategy_id column" % path)
        has_legs = "legs_px" in rd.fieldnames
        for row in rd:
            sid = row.get("strategy_id")
            counts[sid] += 1
            if has_legs and (row.get("legs_px") or "").strip():
                leg_counts[sid] += 1
    return counts, leg_counts, has_legs


def compare(hub_counts, hub_legs, csv_counts, csv_legs, has_legs_col):
    problems = []
    total_hub = sum(hub_counts.values())
    total_csv = sum(csv_counts.values())
    if total_hub != total_csv:
        problems.append("total rows differ: hub embeds %d fills, CSV carries %d"
                        % (total_hub, total_csv))
    for sid, n in sorted(hub_counts.items(), key=lambda kv: str(kv[0])):
        got = csv_counts.get(sid, 0)
        if n != got:
            problems.append("row %s: hub embeds %d fills, CSV carries %d" % (sid, n, got))
    for sid in csv_counts:
        if sid not in hub_counts:
            problems.append("row %s: CSV carries %d rows for a strategy the hub does not have"
                            % (sid, csv_counts[sid]))
    if not has_legs_col:
        missing_legs = {sid: n for sid, n in hub_legs.items() if n}
        if missing_legs:
            problems.append("CSV has no legs_px column but %d row(s) publish per-leg prices: %s"
                            % (len(missing_legs), ", ".join(sorted(missing_legs))))
    else:
        for sid, n in sorted(hub_legs.items(), key=lambda kv: str(kv[0])):
            if not n:
                continue
            got = csv_legs.get(sid, 0)
            if got != n:
                problems.append("row %s: hub carries per-leg prices on %d fill(s), CSV legs_px on %d"
                                % (sid, n, got))
    return problems


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--hub", required=True, help="strategies_hub.json (the file about to be published)")
    ap.add_argument("--csv", required=True, help="all_trades.csv written from the same rows")
    ap.add_argument("--json-out", help="write the measured counts here")
    args = ap.parse_args(argv)

    hub, hub_counts, hub_legs = load_hub_counts(args.hub)
    csv_counts, csv_legs, has_legs = load_csv_counts(args.csv)
    problems = compare(hub_counts, hub_legs, csv_counts, csv_legs, has_legs)

    summary = {
        "hub_generated_at": hub.get("generated_at"),
        "hub_rows": len(hub_counts),
        "hub_fills": sum(hub_counts.values()),
        "csv_fills": sum(csv_counts.values()),
        "hub_leg_priced_fills": sum(hub_legs.values()),
        "csv_leg_priced_fills": sum(csv_legs.values()),
        "csv_has_legs_px": has_legs,
        "problems": problems,
    }
    if args.json_out:
        with open(args.json_out, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(summary, fh, indent=2, sort_keys=True)
            fh.write("\n")
    print("ledger artifacts: hub %d fills / %d leg-priced; CSV %d fills / %d leg-priced"
          % (summary["hub_fills"], summary["hub_leg_priced_fills"],
             summary["csv_fills"], summary["csv_leg_priced_fills"]))
    if problems:
        for p in problems[:40]:
            print("MISMATCH " + p)
        if len(problems) > 40:
            print("... and %d more" % (len(problems) - 40))
        print("ledger artifacts: FAIL (%d problem(s))" % len(problems))
        return 1
    print("ledger artifacts: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
