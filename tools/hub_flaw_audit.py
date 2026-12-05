#!/usr/bin/env python3
"""Independent census of the strategy hub's data quality.

Reads the deployed hub artifact (docs/strategy_hub/strategies_hub.json) and the
trade ledger beside it (docs/strategy_hub/all_trades.json), and prints the counts
that answer "which rows are claims rather than evidence".

This is deliberately independent of the page renderer: the page computes its
verdicts from the same two files, so agreeing with it is a real cross-check, and
disagreeing is a bug in one of the two.

Usage:
  python3 tools/hub_flaw_audit.py                          # origin/main copies
  python3 tools/hub_flaw_audit.py --hub /tmp/hub.json --trades /tmp/all_trades.json
  python3 tools/hub_flaw_audit.py --json-out gaps.json
"""
from __future__ import annotations

import argparse
import collections
import csv
import json
import re
import subprocess
import sys
from pathlib import Path

HUB = "docs/strategy_hub/strategies_hub.json"
TRADES = "docs/strategy_hub/all_trades.json"


def num(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def load_text(path: Path | None, repo_path: str) -> str:
    if path is not None:
        return path.read_text(encoding="utf-8")
    out = subprocess.run(
        ["git", "show", f"origin/main:{repo_path}"],
        capture_output=True, text=True, check=True,
    )
    return out.stdout


def tree_files() -> set[str]:
    out = subprocess.run(
        ["git", "ls-tree", "-r", "--name-only", "origin/main"],
        capture_output=True, text=True, check=True,
    )
    return set(out.stdout.split())


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--hub", type=Path)
    ap.add_argument("--trades", type=Path)
    ap.add_argument("--json-out", type=Path)
    ap.add_argument("--trade-log", type=Path,
                    help="docs/strategy_hub/trade_log.csv, for the second ledger")
    ap.add_argument("--remediation-out", type=Path,
                    help="write the per-row remediation lists (stamp, universe, ledger)")
    args = ap.parse_args()

    hub = json.loads(load_text(args.hub, HUB))
    rows = hub["strategies"]
    ledger = collections.Counter(
        t["strategy_id"] for t in json.loads(load_text(args.trades, TRADES))
    )
    ev = lambda r, k, d=None: (r.get("evidence") or {}).get(k, d) or d

    zero_n = [r["id"] for r in rows if not num(ev(r, "n"))]
    claim_no_trades = [
        r["id"] for r in rows
        if (num(ev(r, "n")) or 0) > 0 and not (ev(r, "trades") or [])
    ]
    ledgerless = [r["id"] for r in rows
                  if (num(ev(r, "n")) or 0) > 0 and ledger.get(r["id"], 0) == 0]
    mismatch = [(r["id"], num(ev(r, "n")), ledger[r["id"]]) for r in rows
                if (num(ev(r, "n")) or 0) > 0 and ledger.get(r["id"], 0) > 0
                and ledger[r["id"]] != num(ev(r, "n"))]
    flat = [(r["id"], ev(r, "mean_net_pct"), ev(r, "n"), ev(r, "t")) for r in rows
            if num(ev(r, "mean_net_pct")) is not None
            and abs(num(ev(r, "mean_net_pct"))) < 0.0005]

    paths = tree_files()
    no_code = [r["id"] for r in rows if not r.get("code_path")]
    broken_code = [r["id"] for r in rows
                   if r.get("code_path") and r["code_path"] not in paths]

    def gates(r):
        n, t = num(ev(r, "n")), num(ev(r, "t"))
        pf, m = num(ev(r, "pf")), num(ev(r, "mean_net_pct"))
        if None in (n, t, pf, m):
            return False
        return n >= 100 and t >= 2 and pf >= 1.2 and m > 0

    passers = [r["id"] for r in rows if gates(r)]
    eliminated = [r for r in rows
                  if str(r.get("falsifier_state", "")).upper() == "TRIGGERED"]
    eliminated_passers = [r["id"] for r in eliminated if gates(r)]
    bt_only_passers = [r["id"] for r in rows if gates(r)
                       and str(r.get("data_kind", "")).startswith("BACKTEST")]

    print(f"hub rows: {len(rows)}  (generated_at {hub.get('generated_at')})")
    print(f"ledger trades: {sum(ledger.values())} across {len(ledger)} ids")
    print()
    print("claims without evidence")
    print(f"  n == 0:                                {len(zero_n)}")
    print(f"  n > 0 but row carries trades == []:    {len(claim_no_trades)}")
    print(f"  n > 0 but 0 trades in the ledger:      {len(ledgerless)}")
    print(f"  n > 0 and ledger count disagrees:      {len(mismatch)}")
    print()
    print("unusable or stale metadata")
    print(f"  no code_path:                          {len(no_code)}")
    print(f"  code_path absent from origin/main:     {len(broken_code)}")
    print()
    print(f"flat P/L (|mean| < 0.0005 %/trade):      {len(flat)}")
    for row in flat:
        print(f"    {row[0]}  mean={row[1]} n={row[2]} t={row[3]}")
    print()
    print("gates (n>=100, t>=2, pf>=1.2, mean>0)")
    print(f"  rows passing all four:                 {len(passers)}")
    print(f"  ...of which backtest-only:             {len(bt_only_passers)}")
    print(f"  falsifier TRIGGERED (board ELIMINATED): {len(eliminated)}")
    print(f"  ...of which still pass all four gates:  {len(eliminated_passers)}")

    if args.remediation_out:
        # Gaps the owning seats list as open TODOs, measured per row so they can be
        # fixed rather than re-surveyed. Each is a decision, not a sweep.
        ledger_csv = collections.Counter()
        stamp = collections.defaultdict(set)
        if args.trade_log:
            for t in csv.DictReader(args.trade_log.read_text(encoding="utf-8").splitlines()):
                ledger_csv[t["row_id"]] += 1
                stamp[t["row_id"]].add(
                    "intraday" if re.search(r"\d:\d\d", t.get("entry_utc") or "") else "dateonly"
                )
        claims = [r for r in rows if (num(ev(r, "n")) or 0) > 0]
        no_both = [r["id"] for r in claims
                   if ledger.get(r["id"], 0) == 0 and ledger_csv.get(r["id"], 0) == 0]
        csv_only = [r["id"] for r in claims
                    if ledger.get(r["id"], 0) > 0 and ledger_csv.get(r["id"], 0) == 0]
        one_cluster = [r["id"] for r in rows if num(ev(r, "n_clusters")) == 1]
        t_unreproducible = [r["id"] for r in rows
                            if (num(ev(r, "t")) or 0) != 0 and num(ev(r, "n_clusters")) == 1]
        no_universe = [r["id"] for r in rows
                       if not (ev(r, "universe") or r.get("universe"))]
        args.remediation_out.write_text(json.dumps({
            "generated_at": hub.get("generated_at"),
            "rows": len(rows),
            "ledger_ids": {"all_trades": len(ledger), "trade_log_csv": len(ledger_csv)},
            "no_ledger_in_either": sorted(no_both),
            "in_all_trades_but_not_trade_log": sorted(csv_only),
            "n_clusters_one": sorted(one_cluster),
            "t_unreproducible_one_cluster": sorted(t_unreproducible),
            "date_only_ledger_rows": sorted(k for k, v in stamp.items() if v == {"dateonly"}),
            "no_universe": sorted(no_universe),
            "status_counts": dict(collections.Counter(str(r.get("status")) for r in rows)),
        }, indent=1) + "\n", encoding="utf-8")
        print(f"\nremediation: no-ledger(either)={len(no_both)} "
              f"all_trades-only={len(csv_only)} one-cluster={len(one_cluster)} "
              f"t-unreproducible={len(t_unreproducible)} no-universe={len(no_universe)}")
        print(f"wrote {args.remediation_out}")

    if args.json_out:
        args.json_out.write_text(json.dumps({
            "generated_at": hub.get("generated_at"),
            "rows": len(rows),
            "ledger_trades": sum(ledger.values()),
            "zero_n": zero_n,
            "claims_without_trades": ledgerless,
            "ledger_count_mismatch": mismatch,
            "flat_pl": flat,
            "no_code_path": no_code,
            "broken_code_path": broken_code,
            "gate_passers": passers,
            "backtest_only_gate_passers": bt_only_passers,
            "eliminated": [r["id"] for r in eliminated],
            "eliminated_that_pass_gates": eliminated_passers,
        }, indent=2) + "\n", encoding="utf-8")
        print(f"\nwrote {args.json_out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
