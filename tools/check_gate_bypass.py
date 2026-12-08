#!/usr/bin/env python3
"""No published hub row may show the fingerprint of a status-less exit.

Why this exists
---------------
``tools/strategy_hub.reclassify_from_trades()`` re-derives every row's status from
its own trades. An exit that ``continue``s without assigning ``s["status"]``
leaves the submitted status in place and skips everything after the exit: the
price-reproduction gate (E0.4), the deflated-Sharpe demotion and the status
ladder. Three such exits existed on the 2026-12-07 board (degenerate ledger,
``except MissingCostError`` and ``if not nets``); all three now assign a status.
``tools/strategy_hub.reclassify_from_trades()`` is now the hub's only ledger
classifier. The post-ingest per-row re-ladder that carried the same two guards as
bare ``return``s (``recompute_status_from_ledger``) was removed once it proved
unreachable: 0 rows ever met its guard, and the board-wide pass after
``apply_measured_ledgers()`` re-laddered the same ledger anyway. This artifact
check therefore covers every producer, because there is exactly one.

``tests/test_hub_status_exits.py`` locks the *shape* in at the AST. This check is
the artifact-level half: it reads the published ``strategies_hub.json`` and fails
when a row carries the fingerprint of an unclassified exit. The two checks are
complementary - the AST test catches a new exit before it ever renders, this one
catches an artifact that was minted by old code, or a reason recorded on a row
that went on to be ranked anyway.

Checks
------
1. ``status`` is present and one of ``strategy_hub.STATUSES`` (never empty,
   never the submitted status of a row that skipped the ladder).
2. Every row that carries trades reached the cost step: ``evidence.cost_status``
   or ``evidence.cost_undeclared_reason`` is present. A row with trades and
   neither has the fingerprint of the MissingCostError exit writing its reason
   into a detached dict.
3. ``evidence.cost_undeclared_reason`` may only sit on a row that is
   BLOCKED_ON_DATA (or RETIRED) with ``status_source == "cost basis undeclared"``.
   A reason on a row that was gated/ranked anyway means the flag and the status
   diverged.
4. ``status_source == "cost basis undeclared"`` requires the reason on the row:
   the status may not be published without the evidence for it.
5. Trades that carry no numeric ``net_pct`` must be BLOCKED_ON_DATA (or RETIRED)
   with ``status_source == "trades carry no numeric net_pct"`` - and that source
   may not appear on a row whose trades are numeric.

Exit 0 = clean, 1 = violations. Prints the split the hub currently publishes
(rows, statuses, cost-undeclared vs not_restatable) so a change in the split is
visible next to the verdict.

    python tools/check_gate_bypass.py                 # check, exit 1 on violation
    python tools/check_gate_bypass.py --json
    python tools/check_gate_bypass.py --hub path/to/strategies_hub.json
"""
from __future__ import annotations

import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from tools.strategy_hub import STATUSES  # noqa: E402

HUB = os.path.join(ROOT, "docs", "strategy_hub", "strategies_hub.json")


def _is_num(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def _nums(nets):
    return [x for x in nets if _is_num(x)]


def _trade_nets(trades):
    return _nums([t.get("net_pct") for t in trades if isinstance(t, dict)])


def check_row(row):
    """(violations, flags) for one published row."""
    rid = row.get("id") or row.get("strategy_id") or "<unnamed>"
    status = row.get("status")
    source = row.get("status_source")
    ev = row.get("evidence") or {}
    trades = ev.get("trades") or []
    reason = ev.get("cost_undeclared_reason")
    violations = []
    flags = {"row": rid, "status": status, "has_trades": bool(trades),
             "cost_undeclared": bool(reason), "cost_status": ev.get("cost_status")}

    if status not in STATUSES:
        violations.append("%s: status %r is not a published status (empty or unknown)"
                          % (rid, status))

    if trades and not ev.get("cost_status") and not reason:
        # The degenerate-ledger gate runs BEFORE the cost restatement on purpose
        # (E0.3 ordering), so a row it blocks legitimately carries no cost_status.
        if not (status == "BLOCKED_ON_DATA" and source == "degenerate ledger"):
            violations.append(
                "%s: %d trade(s) but no evidence.cost_status and no "
                "cost_undeclared_reason - the row carries the fingerprint of an "
                "exit that wrote its reason into a detached evidence dict"
                % (rid, len(trades)))

    if reason:
        if status not in ("BLOCKED_ON_DATA", "RETIRED"):
            violations.append(
                "%s: carries cost_undeclared_reason but is %r - an undeclared cost "
                "may not be ranked or gated under another reason"
                % (rid, status))
        if status == "BLOCKED_ON_DATA" and source != "cost basis undeclared":
            violations.append(
                "%s: BLOCKED_ON_DATA for an undeclared cost but status_source is %r"
                % (rid, source))
        if ev.get("cost_status") or ev.get("cost_basis"):
            violations.append(
                "%s: carries cost_undeclared_reason AND a cost_status/cost_basis - "
                "the row reached the restatement anyway, so the reason and the "
                "gate verdict describe different renders" % (rid,))

    if source == "cost basis undeclared" and not reason:
        violations.append(
            "%s: status_source says the cost is undeclared but no "
            "evidence.cost_undeclared_reason is on the row" % (rid,))

    if trades:
        nets = _trade_nets(trades)
        src_no_nets = source == "trades carry no numeric net_pct"
        if not nets and status not in ("BLOCKED_ON_DATA", "RETIRED"):
            violations.append(
                "%s: %d trade(s) carry no numeric net_pct and the row is %r - "
                "nothing was measured, so the status is the submitted one"
                % (rid, len(trades), status))
        if src_no_nets and nets:
            violations.append(
                "%s: status_source says the trades carry no numeric net_pct but %d "
                "of them do" % (rid, len(nets)))
        if src_no_nets and status == "BLOCKED_ON_DATA" and not nets:
            flags["no_net_pct"] = True
    return violations, flags


def check(hub_path=HUB):
    with open(hub_path, encoding="utf-8") as fh:
        hub = json.load(fh)
    rows = hub.get("strategies") or hub.get("rows") or []
    violations = []
    seen = {"rows": len(rows), "empty_status": 0, "with_trades": 0,
            "cost_undeclared": 0, "not_restatable": 0, "no_net_pct": 0,
            "statuses": {}}
    for row in rows:
        bad, flags = check_row(row)
        violations.extend(bad)
        st = flags["status"]
        seen["statuses"][st] = seen["statuses"].get(st, 0) + 1
        if not st:
            seen["empty_status"] += 1
        if flags["has_trades"]:
            seen["with_trades"] += 1
        if flags["cost_undeclared"]:
            seen["cost_undeclared"] += 1
        if flags["cost_status"] == "not_restatable_from_ledger":
            seen["not_restatable"] += 1
        if flags.get("no_net_pct"):
            seen["no_net_pct"] += 1
    return {"hub": hub_path, "summary": seen, "violations": violations}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--hub", default=HUB)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    rep = check(a.hub)
    if a.json:
        print(json.dumps(rep, indent=1, sort_keys=True))
    else:
        s = rep["summary"]
        print("gate bypass: %d row(s) | %d with trades | %d empty status | "
              "%d cost undeclared | %d not_restatable | %d no numeric net_pct"
              % (s["rows"], s["with_trades"], s["empty_status"],
                 s["cost_undeclared"], s["not_restatable"], s["no_net_pct"]))
        print("statuses: %s" % json.dumps(s["statuses"], sort_keys=True))
    if rep["violations"]:
        print("BLOCKED: %d row(s) show a status-less or divergent exit"
              % len(rep["violations"]))
        for v in rep["violations"][:40]:
            print("  " + v)
        return 1
    print("OK: every row ends with a published status and its reasons agree")
    return 0


if __name__ == "__main__":
    sys.exit(main())
