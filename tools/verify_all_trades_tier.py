#!/usr/bin/env python3
"""Verify the flat trade ledger's `tier` column against the hub's embedded trades.

The flat export (docs/strategy_hub/all_trades.csv) is what outside audits read:
one row per closed trade, flattened out of every row's evidence.trades[]. Until
it carried a `tier` column, a pooled statistic over that file could not tell a
bar replay from a forward paper trade, so any "forward" claim built on it was
uninterpretable.

This checker is deliberately independent of tools/strategy_hub.py: it re-reads
the published CSV and the published strategies_hub.json with stdlib only and
recounts the split from each side.

Contract checked:
  T1  the CSV header's last column is `tier`
  T2  100% of CSV rows carry a non-blank tier
  T3  every CSV tier is one of BACKTEST / PAPER_FORWARD / LIVE_PAPER
  T4  the CSV row count equals the number of trades embedded in the hub JSON
  T5  the two independent splits agree within 0.1% of the total, per bucket

Published mapping for a trade whose `tier` is missing or is an exit label
('pivot','loss',...): BACKTEST - the weakest tier, the same reading
apply_evidence_hygiene() applies at row level. A trade nobody tiered must never
count as forward.

Exit 0 = all checks pass, 1 = a check failed.
Usage: python tools/verify_all_trades_tier.py [--hub-dir DIR] [--tol 0.001]
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_HUB = os.path.join(ROOT, "docs", "strategy_hub")

CANON = ("BACKTEST", "PAPER_FORWARD", "LIVE_PAPER")
SYNONYMS = {"backtest", "bt", "bar replay", "replay"}


def canonical_tier(raw):
    """Published mapping: canonical tiers survive, everything else is BACKTEST."""
    if raw is None:
        return "BACKTEST"
    norm = str(raw).strip()
    if norm.upper() in CANON:
        return norm.upper()
    if norm.lower() in SYNONYMS:
        return "BACKTEST"
    return "BACKTEST"


def count_csv(path):
    with open(path, newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        header = reader.fieldnames or []
        counts = {k: 0 for k in CANON}
        blank = 0
        bad = []
        n = 0
        for row in reader:
            n += 1
            tier = (row.get("tier") or "").strip()
            if not tier:
                blank += 1
                continue
            if tier not in CANON:
                bad.append(tier)
                continue
            counts[tier] += 1
    return {"header": header, "n": n, "counts": counts, "blank": blank,
            "bad": bad, "path": path}


def count_hub(path):
    with open(path, encoding="utf-8") as fh:
        blob = json.load(fh)
    counts = {k: 0 for k in CANON}
    n = 0
    for s in blob.get("strategies") or []:
        for t in ((s.get("evidence") or {}).get("trades") or []):
            n += 1
            counts[canonical_tier(t.get("tier") if isinstance(t, dict) else None)] += 1
    return {"n": n, "counts": counts, "path": path,
            "generated_at": blob.get("generated_at")}


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("--hub-dir", default=DEFAULT_HUB)
    ap.add_argument("--tol", type=float, default=0.001,
                    help="max allowed disagreement as a share of the total (0.1%%)")
    a = ap.parse_args(argv[1:])

    csvp = os.path.join(a.hub_dir, "all_trades.csv")
    jsonp = os.path.join(a.hub_dir, "strategies_hub.json")
    for p in (csvp, jsonp):
        if not os.path.exists(p):
            print("FAIL: missing artifact " + p)
            return 1

    c = count_csv(csvp)
    h = count_hub(jsonp)
    fails = []

    if not c["header"] or c["header"][-1] != "tier":
        fails.append("T1: header's last column is %r, expected 'tier'"
                     % (c["header"][-1] if c["header"] else None))
    if c["blank"]:
        fails.append("T2: %d of %d CSV rows have a blank tier" % (c["blank"], c["n"]))
    if c["bad"]:
        fails.append("T3: %d non-canonical tier value(s), e.g. %r"
                     % (len(c["bad"]), sorted(set(c["bad"]))[:5]))
    if c["n"] != h["n"]:
        fails.append("T4: CSV has %d rows, hub embeds %d trades (delta %+d)"
                     % (c["n"], h["n"], h["n"] - c["n"]))
    total = h["n"] or 1
    print("ledger: %s" % csvp)
    print("hub   : %s (generated_at %s) - %d embedded trades"
          % (jsonp, h.get("generated_at"), h["n"]))
    print("rows  : %d CSV rows, %d blank tier, %d non-canonical"
          % (c["n"], c["blank"], len(c["bad"])))
    print()
    print("%-14s %10s %8s %10s %8s %10s" %
          ("tier", "csv", "csv %", "hub", "hub %", "delta %pt"))
    for k in CANON:
        cs, hs = c["counts"][k], h["counts"][k]
        cp, hp = 100.0 * cs / total, 100.0 * hs / total
        delta = abs(cs - hs) / total
        print("%-14s %10d %7.3f%% %10d %7.3f%% %9.3f" % (k, cs, cp, hs, hp, 100 * delta))
        if delta > a.tol:
            fails.append("T5: %s disagrees by %.4f%% of the total (tolerance %.2f%%)"
                         % (k, 100 * delta, 100 * a.tol))
    forw_csv = c["counts"]["PAPER_FORWARD"] + c["counts"]["LIVE_PAPER"]
    forw_hub = h["counts"]["PAPER_FORWARD"] + h["counts"]["LIVE_PAPER"]
    print()
    print("split  : backtest %d / forward %d / paper_forward %d / live_paper %d"
          % (c["counts"]["BACKTEST"], forw_csv, c["counts"]["PAPER_FORWARD"],
             c["counts"]["LIVE_PAPER"]))
    print("         (hub side: backtest %d / forward %d)"
          % (h["counts"]["BACKTEST"], forw_hub))

    if fails:
        print()
        for f in fails:
            print("FAIL " + f)
        return 1
    print()
    print("PASS: tier on 100%% of rows; split matches the hub within %.2f%%"
          % (100 * a.tol))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
