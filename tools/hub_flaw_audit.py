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

Gate (invariants 1/3/4; invariant 2 is hub_ledger_export.py --check's job):
  python3 tools/hub_flaw_audit.py \
      --hub docs/strategy_hub/strategies_hub.json \
      --trades docs/strategy_hub/all_trades.json \
      --trade-log docs/strategy_hub/trade_log.csv --warn-only   # exit 0, prints WARN
  # drop --warn-only to arm it (exit 2 on the first violation).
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


def population_identity(hub: dict, csv_rows: list[dict]) -> dict:
    """Invariant 4: the published population must equal the published ledger.

    strategies_hub.json and trade_log.csv are written in the same render, so the
    closed trades the payload counts and the rows the CSV carries have to be the
    same set. Keyed on the payload's own trade_id formula (agent:row_id:idx),
    which is what the renderer stamps into the CSV - so this compares the two
    artifacts to each other, not to a re-derivation nobody can check.
    """
    expected: dict[str, str] = {}
    for r in hub.get("strategies") or []:
        trades = (r.get("evidence") or {}).get("trades") or []
        for i in range(len(trades)):
            expected["%s:%s:%d" % (r.get("agent"), r.get("id"), i)] = r.get("id")
    actual = [str(t.get("trade_id") or "") for t in csv_rows]
    actual_set = set(actual)
    missing = [k for k in expected if k not in actual_set]
    by_row: dict[str, int] = {}
    for k in missing:
        by_row[expected[k]] = by_row.get(expected[k], 0) + 1
    dup = sorted(k for k, c in collections.Counter(actual).items() if c > 1)
    tv = hub.get("timestamp_view") or {}
    declared = {k: int(tv.get(k) or 0) for k in
                ("intraday_trades", "date_only_trades", "unknown_trades")}
    csv_kinds = collections.Counter(str(t.get("stamp_kind") or "unknown")
                                    for t in csv_rows)
    return {
        "payload_trades": len(expected),
        "csv_rows": len(actual),
        "missing_from_csv": len(missing),
        "missing_by_row": by_row,
        "extra_ids_not_in_payload": sorted(actual_set - set(expected))[:20],
        "duplicate_ids": dup[:20],
        "declared_total": sum(declared.values()),
        "declared_kinds": declared,
        "csv_kinds": {k: csv_kinds.get(k, 0) for k in
                      ("intraday", "date_only", "unknown")},
        "ok": (not missing and not dup and len(actual) == len(expected)
               and declared.get("intraday_trades") == csv_kinds.get("intraday", 0)
               and declared.get("date_only_trades") == csv_kinds.get("date_only", 0)
               and declared.get("unknown_trades") == csv_kinds.get("unknown", 0)),
    }


def gate_violations(hub: dict, ledger: collections.Counter,
                    csv_rows: list[dict] | None) -> tuple[list[str], dict | None]:
    """The invariants that make a published number checkable (1, 3, 4).

    Invariant 2 (aggregate reconciliation against the CSV) is deliberately NOT
    re-implemented here: `tools/hub_ledger_export.py --check` already recomputes
    mean/t/pf/clusters with the hub's own clustered_stats() and exits 2 on drift,
    so the gate calls that tool rather than duplicating its arithmetic.

    Returns (violation strings, population_identity result or None).
    """
    num_or = lambda v: num(v) or 0
    out: list[str] = []
    ev = lambda r, k: (r.get("evidence") or {}).get(k)

    ledgerless = [r["id"] for r in hub["strategies"]
                  if num_or(ev(r, "n")) > 0 and ledger.get(r["id"], 0) == 0]
    mismatch = [(r["id"], num_or(ev(r, "n")), ledger[r["id"]]) for r in hub["strategies"]
                if num_or(ev(r, "n")) > 0 and ledger.get(r["id"], 0) > 0
                and ledger[r["id"]] != num_or(ev(r, "n"))]
    if ledgerless:
        out.append("1 ledger-presence: %d row(s) claim n>0 with no ledger trades (%s%s)"
                   % (len(ledgerless), ", ".join(ledgerless[:4]),
                      "..." if len(ledgerless) > 4 else ""))
    if mismatch:
        out.append("1 ledger-presence: %d row(s) publish n != ledger count (%s)"
                   % (len(mismatch), ", ".join("%s n=%g ledger=%d" % m
                                                for m in mismatch[:3])))

    no_clock = [r["id"] for r in hub["strategies"]
                if num_or(ev(r, "t")) != 0 and num(ev(r, "n_clusters")) == 1]
    if no_clock:
        out.append("3 clustered-t-without-clock: %d row(s) publish a t from one "
                   "cluster (%s)" % (len(no_clock), ", ".join(no_clock[:4])))

    pop = population_identity(hub, csv_rows) if csv_rows is not None else None
    if pop is not None:
        if pop["missing_from_csv"]:
            biggest = sorted(pop["missing_by_row"].items(), key=lambda x: -x[1])[:4]
            out.append("4 population-identity: %d trade(s) published in the payload "
                       "are absent from trade_log.csv (%s)" % (
                           pop["missing_from_csv"],
                           ", ".join("%s x%d" % b for b in biggest)))
        if pop["duplicate_ids"]:
            out.append("4 population-identity: %d duplicated trade_id(s) in the CSV"
                       % len(pop["duplicate_ids"]))
        if len(pop["extra_ids_not_in_payload"]):
            out.append("4 population-identity: CSV carries trade_ids the payload does "
                       "not (>=%d)" % len(pop["extra_ids_not_in_payload"]))
        # Only meaningful once the populations themselves agree: a missing trade
        # already explains a kind-count difference, so reporting both would count
        # one defect twice.
        dk, ck = pop["declared_kinds"], pop["csv_kinds"]
        bad = [k for k in ("intraday", "date_only", "unknown")
               if dk.get(k + "_trades" if k != "unknown" else "unknown_trades") != ck[k]]
        if bad and not pop["missing_from_csv"] and not pop["duplicate_ids"]:
            out.append("4 population-identity: timestamp_view disagrees with the CSV "
                       "on %s (%s)" % (", ".join(bad), ", ".join(
                           "%s json=%s csv=%s" % (k,
                                                  dk.get(k + "_trades" if k != "unknown" else "unknown_trades"),
                                                  ck[k]) for k in bad)))
    return out, pop


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--hub", type=Path)
    ap.add_argument("--trades", type=Path)
    ap.add_argument("--json-out", type=Path)
    ap.add_argument("--trade-log", type=Path,
                    help="docs/strategy_hub/trade_log.csv, for the second ledger")
    ap.add_argument("--remediation-out", type=Path,
                    help="write the per-row remediation lists (stamp, universe, ledger)")
    ap.add_argument("--check", action="store_true",
                    help="gate: exit 2 if any checkable invariant is violated")
    ap.add_argument("--warn-only", action="store_true",
                    help="run --check but always exit 0 (advisory rollout mode)")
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

    csv_rows = None
    ledger_csv = collections.Counter()
    stamp = collections.defaultdict(set)
    if args.trade_log:
        csv_rows = list(csv.DictReader(
            args.trade_log.read_text(encoding="utf-8").splitlines()))
        for t in csv_rows:
            ledger_csv[t["row_id"]] += 1
            stamp[t["row_id"]].add(
                "intraday" if re.search(r"\d:\d\d", t.get("entry_utc") or "") else "dateonly"
            )

    gate, pop = gate_violations(hub, ledger, csv_rows)
    if pop is not None:
        print("published population (invariant 4)")
        print(f"  payload closed trades:                 {pop['payload_trades']}")
        print(f"  trade_log.csv rows:                    {pop['csv_rows']}")
        print(f"  missing from the CSV:                  {pop['missing_from_csv']}"
              f" trade(s) across {len(pop['missing_by_row'])} row(s)")
        for rid, cnt in sorted(pop["missing_by_row"].items(), key=lambda x: -x[1])[:8]:
            print(f"    {rid}  {cnt}")
        print(f"  duplicated trade_ids in the CSV:       {len(pop['duplicate_ids'])}")
        print(f"  timestamp_view total vs CSV rows:      {pop['declared_total']} vs {pop['csv_rows']}")
        _dk, _ck = pop["declared_kinds"], pop["csv_kinds"]
        print("  stamp kinds json/csv:                  "
              f"intraday {_dk['intraday_trades']}/{_ck['intraday']}  "
              f"date_only {_dk['date_only_trades']}/{_ck['date_only']}  "
              f"unknown {_dk['unknown_trades']}/{_ck['unknown']}")
        print()

    if args.check or args.warn_only:
        mode = "WARN" if args.warn_only else "FAIL"
        print(f"integrity gate ({mode} mode, invariants 1/3/4; 2 is delegated to "
              "hub_ledger_export.py --check)")
        if not gate:
            print("  PASS  no violation in the invariants this tool owns")
        for v in gate:
            print(f"  {mode}  {v}")
        if args.trade_log is None:
            print("  SKIP  invariant 4 needs --trade-log docs/strategy_hub/trade_log.csv")
        print()

    if args.remediation_out:
        # Gaps the owning seats list as open TODOs, measured per row so they can be
        # fixed rather than re-surveyed. Each is a decision, not a sweep.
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
            "population_identity": pop,
            "gate_violations": gate,
        }, indent=2) + "\n", encoding="utf-8")
        print(f"\nwrote {args.json_out}")

    if args.check and not args.warn_only and gate:
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
