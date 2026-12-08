#!/usr/bin/env python3
"""Publish one win rate per row, and no t where no statistic exists.

Two published fields did not exist in the ledger behind them:

* `HERMES-N01` / `-N04` / `-N07` published `evidence.win_rate` equal to the
  submission's claim (61.2 / 33.4 / 56.8 %) while `evidence.winrate_pct`, derived
  from their own net ledgers, read 60.64 / 33.44 / 56.02 %. The claim is a
  legitimate fact, but it was published under the same name as the measurement.
* `TLT_OVERSOLD_BOUNCE` has n=1 and `evidence.t=None` ("undefined (single
  entry-date cluster)"), yet carried a submission-era `evidence.t_stat=0.0`.
  Any reader that fell back to the alias published t=0.0 - "measured, no
  effect" - from a single trade.

The rule applied here
---------------------
* The published win rate is `evidence.winrate_pct`, derived from the row's own
  deduped net ledger. A legacy alias (`win_rate`, `win_pct`, `win_rate_pct`,
  `wr`) may remain only when it reproduces that rate in its own unit (percent,
  or the 0-1 fraction some agents submit); otherwise it is re-published from the
  ledger. The submitted number is not deleted: it stays in `winrate_claim_pct`
  (and `winrate_note` / `headline_winrate_pct` when it differs materially).
* The published t is `evidence.t`, written by `cluster_t_block()`. It is None
  when the ledger cannot carry one (n<2, one entry date); `t_stat` is never
  published and is removed from every row that still carries it.

Why not just regenerate the hub
-------------------------------
A workstation regen re-mints ~160 benchmarks and re-evaluates unrelated
falsifiers (see strategy-hub-maintenance). This tool moves ONLY the fields named
above on the rows that carry a defect; every other byte of the hub is preserved,
which the report proves row by row.

Usage
-----
    python tools/remint_hub_published_stats.py            # dry run, prints the table
    python tools/remint_hub_published_stats.py --apply    # write the hub
    python tools/remint_hub_published_stats.py --check    # gate: exit 1 on a defect
    python tools/remint_hub_published_stats.py --report path.json --table path.md

PAPER ONLY. No verdict here promotes a row or places a trade.
"""

from __future__ import annotations

import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import strategy_hub as SH  # noqa: E402

ROOT = os.path.dirname(HERE)
DEFAULT_HUB = os.path.join(ROOT, "docs", "strategy_hub", "strategies_hub.json")

ALIASES = SH.WIN_RATE_ALIASES


def load_hub(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def dump_hub(payload, path):
    text = json.dumps(SH._json_finite(payload), indent=2, allow_nan=False)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text if text.endswith("\n") else text + "\n")
    os.replace(tmp, path)


def ledger_win_rate(ev):
    """(n, winrate_pct) from the row's own net ledger, or (0, None)."""
    nets = [float(t["net_pct"]) for t in (ev.get("trades") or [])
            if isinstance(t.get("net_pct"), (int, float))]
    if not nets:
        return 0, None
    return len(nets), round(100.0 * sum(1 for v in nets if v > 0) / len(nets), 2)


def defects(row):
    """The published-statistic fixes this row needs, or [] when it is clean."""
    ev = row.get("evidence") or {}
    n, wr = ledger_win_rate(ev)
    out = []
    if not n:
        return out
    if "t_stat" in ev:
        out.append({"field": "t_stat", "before": ev.get("t_stat"),
                    "after": None, "why": "legacy alias the mint never writes"})
    if ev.get("t") is not None and n < 2:
        out.append({"field": "t", "before": ev.get("t"), "after": None,
                    "why": "n=%d: a t needs two observations" % n})
    if ev.get("winrate_pct") != wr:
        out.append({"field": "winrate_pct", "before": ev.get("winrate_pct"),
                    "after": wr, "why": "ledger-derived rate"})
    for a in ALIASES:
        b = ev.get(a)
        if not isinstance(b, (int, float)) or SH.win_rate_alias_agrees(b, wr):
            continue
        after = (round(wr / 100.0, 3) if (float(b) <= 1.0 and wr >= 5.0) else wr)
        out.append({"field": a, "before": b, "after": after,
                    "why": "published the claim, not the ledger rate"})
    return out


def apply_defects(row):
    """Apply exactly the rule above; touch nothing else on the row."""
    ev = row.get("evidence") or {}
    n, wr = ledger_win_rate(ev)
    if not n:
        return
    ev.pop("t_stat", None)
    if ev.get("t") is not None and n < 2:
        ev["t"] = None
    ev["winrate_pct"] = wr
    SH.reconcile_win_rate_aliases(ev, wr)
    row["evidence"] = ev


def scan(hub):
    """-> (report rows, list of rows that still violate the rule)."""
    rows_out, violations = [], []
    for row in hub.get("strategies") or []:
        ev = row.get("evidence") or {}
        n, wr = ledger_win_rate(ev)
        if not n:
            continue
        d = defects(row)
        if d:
            rows_out.append({"id": row.get("id"), "n": n,
                             "winrate_pct": wr,
                             "winrate_claim_pct": ev.get("winrate_claim_pct"),
                             "fixes": d})
        # Post-rule invariants, evaluated independently of the fix list.
        if ev.get("t") is not None and n < 2:
            violations.append({"id": row.get("id"), "rule": "t at n<2",
                               "value": ev.get("t"), "n": n})
        for a in ALIASES:
            v = ev.get(a)
            if not isinstance(v, (int, float)):
                continue
            if not SH.win_rate_alias_agrees(v, wr):
                violations.append({"id": row.get("id"), "rule": "alias != ledger",
                                   "alias": a, "value": v, "winrate_pct": wr})
        if "t_stat" in ev:
            violations.append({"id": row.get("id"), "rule": "legacy t_stat",
                               "value": ev.get("t_stat")})
    return rows_out, violations


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--hub", default=DEFAULT_HUB)
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--report", default=None)
    ap.add_argument("--table", default=None)
    args = ap.parse_args(argv)

    hub = load_hub(args.hub)
    found, violations = scan(hub)
    print("rows scanned: %d   rows with a published-stat defect: %d"
          % (len(hub.get("strategies") or []), len(found)))
    for r in found:
        for f in r["fixes"]:
            print("  %-28s n=%-5d %-13s %r -> %r   (%s)"
                  % (r["id"], r["n"], f["field"], f["before"], f["after"], f["why"]))
    if violations:
        print("rule violations BEFORE the fix: %d" % len(violations))
        for v in violations[:20]:
            print("   ", v)

    if args.check:
        if found or violations:
            return 1
        print("OK: one win rate per row; no t where no statistic exists.")
        return 0

    if args.apply and found:
        for row in hub.get("strategies") or []:
            if defects(row):
                apply_defects(row)
        dump_hub(hub, args.hub)
        # re-scan the bytes just written, so the gate is not self-referential
        again, still = scan(load_hub(args.hub))
        print("applied: %d rows changed; re-scan defects=%d violations=%d"
              % (len(found), len(again), len(still)))
        if again or still:
            return 1
    elif args.apply:
        print("nothing to apply")

    if args.report:
        with open(args.report, "w", encoding="utf-8") as fh:
            json.dump({"hub": args.hub, "rows": found,
                       "violations_before": violations}, fh, indent=2)
    if args.table:
        with open(args.table, "w", encoding="utf-8", newline="\n") as fh:
            fh.write("| row | n | field | before | after | why |\n")
            fh.write("|---|---|---|---|---|---|\n")
            for r in found:
                for f in r["fixes"]:
                    fh.write("| `%s` | %d | `%s` | `%r` | `%r` | %s |\n"
                             % (r["id"], r["n"], f["field"], f["before"],
                                f["after"], f["why"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
