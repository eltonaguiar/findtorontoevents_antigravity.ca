#!/usr/bin/env python3
"""Standing replicability audit of the strategy hub.

Reads docs/strategy_hub/strategies_hub.json and docs/strategy_hub/trade_log.csv
(read-only; never writes into docs/strategy_hub/) and prints:

  * a per-row replicability class table
  * per-row flags (universe, cost, ledger, timestamp kind, forward-tier trades)
  * exact counts for every class and flag, then a summary

Classes
  A  code_path declared, resolves on disk, cited by exactly one row
  B  code_path declared and resolves, but shared by N>1 rows
  C  no code_path (prose rule only)

Flags
  universe   row declares a universe (top level or evidence block)
  cost       row declares cost_bps_rt
  ledger     trade_log.csv has >=1 row for this row_id
  stamps     intraday / date_only / unknown ledger timestamps
  forward    forward-tier trades (tier contains FORWARD/PROVEN)

Stdlib only, no network, exits 0.
"""
from __future__ import annotations

import argparse
import collections
import csv
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
HUB_JSON = os.path.join(ROOT, "docs", "strategy_hub", "strategies_hub.json")
TRADE_LOG = os.path.join(ROOT, "docs", "strategy_hub", "trade_log.csv")

FORWARD_TIERS = ("FORWARD", "PROVEN", "PAPER_FORWARD")


def rows_of(doc):
    for key in ("strategies", "rows"):
        if isinstance(doc.get(key), list):
            return doc[key]
    raise SystemExit("no strategies/rows list in strategies_hub.json")


def stamp_kind(r):
    eu, ee = (r.get("entry_utc") or "").strip(), (r.get("entry_et") or "").strip()
    if not eu and not ee:
        return "unknown"
    s = eu or ee
    return "intraday" if ":" in s else "date_only"


def load_ledger(path):
    """row_id -> {n, stamps Counter, forward_n}."""
    out = collections.defaultdict(lambda: {"n": 0, "stamps": collections.Counter(), "forward_n": 0})
    if not os.path.exists(path):
        return out
    with open(path, newline="") as fh:
        for r in csv.DictReader(fh):
            rid = r.get("row_id") or ""
            rec = out[rid]
            rec["n"] += 1
            rec["stamps"][stamp_kind(r)] += 1
            tier = (r.get("tier") or "").upper()
            if any(t in tier for t in FORWARD_TIERS):
                rec["forward_n"] += 1
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(
        description="Replicability audit of docs/strategy_hub (read-only, stdlib only).")
    ap.add_argument("--quiet", action="store_true", help="summary counts only, no per-row table")
    ap.add_argument("--json", action="store_true", help="print the summary as JSON")
    args = ap.parse_args(argv)

    doc = json.load(open(HUB_JSON))
    rows = rows_of(doc)
    ledger = load_ledger(TRADE_LOG)

    path_rows = collections.Counter()
    for r in rows:
        cp = (r.get("code_path") or "").strip()
        if cp:
            path_rows[cp] += 1

    cls_counts = collections.Counter()
    flag = collections.Counter()
    stamp_tot = collections.Counter()
    per_row = []
    for r in rows:
        rid = str(r.get("id") or r.get("name") or "?")
        cp = (r.get("code_path") or "").strip()
        resolves = bool(cp) and os.path.exists(os.path.join(ROOT, cp))
        if not cp:
            cls = "C"
        elif resolves and path_rows[cp] == 1:
            cls = "A"
        else:
            cls = "B" if resolves else "C"
        ev = r.get("evidence") or {}
        has_universe = bool(r.get("universe") or ev.get("universe"))
        has_cost = r.get("cost_bps_rt") is not None
        led = ledger.get(rid)
        stamps = led["stamps"] if led else collections.Counter()
        kind = "intraday" if stamps.get("intraday") else (
            "date_only" if stamps.get("date_only") else (
                "unknown" if stamps.get("unknown") else "none"))
        fwd = (led["forward_n"] if led else 0) + (1 if "FORWARD" in str(ev.get("tier", "")).upper()
                                                or "PROVEN" in str(ev.get("tier", "")).upper() else 0)
        cls_counts[cls] += 1
        flag["universe"] += has_universe
        flag["cost"] += has_cost
        flag["ledger"] += bool(led and led["n"])
        stamp_tot[kind] += 1
        flag["forward"] += fwd > 0
        per_row.append((rid, cls, "Y" if resolves else "n", path_rows.get(cp, 0) if cp else 0,
                        "Y" if has_universe else "-", "Y" if has_cost else "-",
                        led["n"] if led else 0, kind, fwd))

    if not args.quiet:
        print(f"{'row':28s} cls res shares univ cost ledger stamps fwd")
        for (rid, cls, res, shares, u, c, n, kind, fwd) in per_row:
            print(f"{rid[:28]:28s} {cls}   {res:3s} {shares:6d} {u:4s} {c:4s} {n:6d} {kind:8s} {fwd}")

    print()
    print(f"hub generated_at       {doc.get('generated_at')}")
    print(f"rows                   {len(rows)}")
    print(f"class A (unique code)  {cls_counts['A']}")
    print(f"class B (shared code)  {cls_counts['B']}")
    print(f"class C (no code)      {cls_counts['C']}")
    print(f"distinct code_paths    {len(path_rows)}")
    print(f"flag universe          {flag['universe']}")
    print(f"flag cost_bps_rt       {flag['cost']}")
    print(f"flag per-trade ledger  {flag['ledger']}")
    for k in ("intraday", "date_only", "unknown", "none"):
        if stamp_tot[k]:
            print(f"ledger stamps {k:8s} {stamp_tot[k]}")
    print(f"flag forward-tier      {flag['forward']}")
    if args.json:
        print(json.dumps({"generated_at": doc.get("generated_at"), "rows": len(rows),
                          "classes": dict(cls_counts), "flags": dict(flag),
                          "stamps": dict(stamp_tot)}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
