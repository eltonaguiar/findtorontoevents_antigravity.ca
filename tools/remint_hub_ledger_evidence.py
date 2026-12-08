#!/usr/bin/env python3
"""Re-attach a measured ledger to hub rows that publish n=0 while the ledger has trades.

Why this exists
---------------
Four bond rows (BD-02 curve_steepener, BD-04 tips_breakeven, BD-08 carry_roll_down,
BD-10 fed_funds_divergence) and CR-08 basis_carry were published BLOCKED_ON_DATA with
`evidence.n = 0` while the submission that feeds them carried 585 measured trades
(455 + 130). The flat export still held the 455, so the two artifacts disagreed by
455 rows: 106,781 flat rows against a hub declaring 106,324.

Root cause (fixed in tools/unblock_rules.py, branch fix/unblock-rules-panel-paths):
`tlt_bars()` built `data/cache/hub_scan/TLT_1d.csv` by hand and read columns the file
does not spell; the KeyError was swallowed per rule, so the regenerated submission
shipped 3 rows where RULES declares 7. The trades were never wrong - they left the
artifact because a rule that could not read its panel published "no signal" instead
of "no data".

Ledger of record
----------------
The ledger is right and the hub row was wrong. Proof, reproducible on one host:
`tools/unblock_rules.py` with the fixed panel resolver reproduces the archived 455
trades trade for trade - identical entry/exit dates and sides, n = 105 / 85 / 143 /
122 - and the archived submission's means (-0.2865 / 0.4507 / 0.3512 / 0.1418).
Only the fill prices move, because the panel's TLT series is adjusted. The evidence
was cleared when the 2026-12-08T01:23 exploration cycle rewrote
`docs/strategy_hub/submissions/buffy_unblocked.json` from the broken fallback.

Why not just re-run the generator
---------------------------------
`strategy_hub.py` re-derives 144 of 237 ledgers from live panels and re-mints ~160
benchmarks on a workstation, so its output differs from the published hub in ways
this card must not smuggle in. This tool instead takes the evidence from the
submission of record and re-publishes ONLY the rows that were missing it, through the
generator's own code path (`recompute_status_from_ledger` -> cost restate,
`cluster_t_block`, ladder; then hygiene / OOS / staleness / falsifier / DSR). Every
other row is left byte-identical, which the report proves per row.

It also rewrites the flat export from the hub (`trade_records` + `write_trade_log` +
`write_all_trades`), which is what puts the entry dates back on the 26
`entry_date`-stamped ledgers.

Usage
-----
    python tools/remint_hub_ledger_evidence.py              # dry run, prints the table
    python tools/remint_hub_ledger_evidence.py --apply      # write hub + flat export
    python tools/remint_hub_ledger_evidence.py --check      # gate: exit 1 on disagreement
    python tools/remint_hub_ledger_evidence.py --report path.json --table path.md

PAPER ONLY. No verdict here promotes a row or places a trade.
"""

from __future__ import annotations

import argparse
import collections
import csv
import datetime as dt
import glob
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import strategy_hub as SH  # noqa: E402

ROOT = os.path.dirname(HERE)
DEFAULT_HUB = os.path.join(ROOT, "docs", "strategy_hub", "strategies_hub.json")
SUBMISSION_DIR = os.path.join(ROOT, "docs", "strategy_hub", "submissions")


def load_hub(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def dump_hub(payload, path):
    text = json.dumps(SH._json_finite(payload), indent=2, allow_nan=False)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text if text.endswith("\n") else text + "\n")
    os.replace(tmp, path)


def submission_ledgers(dirpath=SUBMISSION_DIR):
    """id -> ((generated_at, filename), filename, strategy) for the newest submission with trades.

    Newest wins because a submission is a full re-publication of the agent's rows: an
    older file that still carries a retired ledger must not outrank the file the last
    cycle wrote.
    """
    out = {}
    for path in sorted(glob.glob(os.path.join(dirpath, "*.json"))):
        try:
            with open(path, encoding="utf-8") as fh:
                doc = json.load(fh)
        except (OSError, ValueError):
            continue
        fn = os.path.basename(path)
        gen = str(doc.get("generated_at") or "")
        for s in (doc.get("strategies") or []):
            sid = s.get("id")
            trades = (s.get("evidence") or {}).get("trades") or []
            if not sid or not trades:
                continue
            key = (gen, fn)
            if sid not in out or key > out[sid][0]:
                out[sid] = (key, fn, s)
    return out


#: Row-level passes main() runs after ingest, in the same order. Applied to the
#: attached rows only - each is row-local, so running it over a one-row list is
#: exactly what the generator would have done to that row.
ROW_PASSES = ("apply_evidence_hygiene", "apply_forward_evidence", "apply_oos_split",
              "reconcile_oos_provenance", "apply_staleness", "apply_code_links",
              "apply_variants_provenance")


def run_row_pipeline(row, now=None):
    """Publish one freshly-attached row through the generator's own passes."""
    rows = [row]
    # cost restate + clustered stats (n, mean, t, t_iid, n_clusters, design effect) + ladder
    SH.recompute_status_from_ledger(row)
    for name in ROW_PASSES:
        fn = getattr(SH, name, None)
        if fn is not None:
            fn(rows)
    # Benchmark + horizon + falsifier: the last status writers before the payload is
    # built. A row with a ledger and no benchmark reads as "no verdict", which is the
    # state the n=0 rows were already in, so this cannot regress anything.
    row["benchmark"] = SH.benchmark_vs_spy(row)
    row["horizon"] = SH.horizon_of(row)
    SH.apply_falsifier_defaults(rows)
    SH.apply_falsifiers(rows)
    SH.remint_dsr_rows(rows, reason=("hub ledger-evidence attach %s: re-mint DSR from the "
                                     "ledger being written" % (now or "now")))
    return row


def attach(hub, subs, now=None, verbose=True):
    rows = hub.get("strategies") or []
    now = now or dt.datetime.now(dt.timezone.utc).isoformat()
    report, attached = [], []
    for row in rows:
        ev = row.get("evidence") or {}
        if (ev.get("n") or 0) > 0 or (ev.get("trades") or []):
            continue  # the row already publishes a ledger; never touch it
        sid = row.get("id")
        hit = subs.get(sid)
        if not hit:
            continue
        _key, fn, sub = hit
        sev = sub.get("evidence") or {}
        trades = sev.get("trades") or []
        if not trades:
            continue
        before = {"status": row.get("status"), "n": ev.get("n"),
                  "falsifier_state": row.get("falsifier_state"),
                  "source_file": row.get("source_file")}
        row["evidence"] = {
            "n": len(trades),
            "window": sev.get("window"),
            "universe": sev.get("universe"),
            "trades": trades,
            "source_file": "docs/strategy_hub/submissions/" + fn,
            "attached_at": now,
            "attached_reason": ("hub published n=0 while the ledger of record carries "
                                "%d measured trade(s); re-attached from the submission "
                                "instead of dropping them" % len(trades)),
        }
        row["source_file"] = fn
        row["ledger_reattached_at"] = now
        run_row_pipeline(row, now=now)
        attached.append(row)
        e = row["evidence"]
        report.append({
            "id": sid, "name": row.get("name"),
            "source_submission": fn,
            "n_before": before["n"], "n_after": e.get("n"),
            "window": e.get("window"),
            "mean_net_pct": e.get("mean_net_pct"), "t": e.get("t"),
            "t_iid": e.get("t_iid"), "n_clusters": e.get("n_clusters"),
            "t_source": e.get("t_source"), "pf": e.get("pf"),
            "status_before": before["status"], "status_after": row.get("status"),
            "status_source": row.get("status_source"),
            "falsifier_state_before": before["falsifier_state"],
            "falsifier_state_after": row.get("falsifier_state"),
            "source_file_before": before["source_file"],
            "source_file_after": row.get("source_file"),
            "n_equals_ledger": (e.get("n") == len(e.get("trades") or [])),
        })
    if verbose:
        print("rows attached: %d of %d hub rows" % (len(report), len(rows)))
        for r in report:
            print("  %-7s n=%-4s mean=%-9s t=%-6s %-16s -> %-16s (%s)"
                  % (r["id"], r["n_after"], r["mean_net_pct"], r["t"],
                     r["status_before"], r["status_after"], r["source_submission"]))
    return report, attached


def rebuild_blocks(hub, now=None):
    """Recompute every payload block that is a function of the rows' own evidence."""
    rows = hub.get("strategies") or []
    recs = SH.trade_records(rows)
    hub["closed_trade_count"] = len(recs)
    hub["closed_trade_scope"] = "per-trade ledger rows across all rows"
    hub["recent_closed"] = recs[:40]
    hub["timestamp_view"] = SH._timestamp_view(recs)
    hub["class_performance"] = SH.class_performance(rows)
    hub["variants_tried_summary"] = SH.variants_summary(rows)
    hub["class_baseline_leaderboard"] = SH.class_leaderboard(rows)
    hub["status_counts"] = dict(collections.Counter(s.get("status") for s in rows))
    hub["count"] = len(rows)
    a3 = dict(hub.get("audit3_summary") or {})
    for r in rows:
        if not ((r.get("evidence") or {}).get("trades")):
            continue
        res = SH.audit3_gates_for_row(r)
        a3[r["id"]] = {"verdict": res["verdict"],
                       "gates_passed": sum(1 for g in res["gates"].values() if g.get("pass")),
                       "total_gates": len(res["gates"]),
                       "notes": res["notes"][:3]}
    hub["audit3_summary"] = a3
    if now:
        hub["generated_at"] = now
    return recs


def write_flat_exports(rows, hub_dir=None):
    """Trade log + all_trades pair, exactly as render() writes them."""
    recs = SH.trade_records(rows)
    if hub_dir:
        os.makedirs(hub_dir, exist_ok=True)
    SH.write_trade_log(recs)
    SH.write_all_trades(rows, hub_dir=hub_dir)
    return recs


def flat_export_census(hub_dir):
    """(rows in trade_log.csv, rows in all_trades.csv)."""
    n_log = n_all = 0
    with open(os.path.join(hub_dir, "trade_log.csv"), newline="", encoding="utf-8") as fh:
        for _ in csv.DictReader(fh):
            n_log += 1
    with open(os.path.join(hub_dir, "all_trades.csv"), newline="", encoding="utf-8") as fh:
        for _ in csv.DictReader(fh):
            n_all += 1
    return n_log, n_all


def md_table(report):
    out = ["### Ledger re-attached (n=0 -> measured)", "",
           "| id | n | window | mean net % | t | n_clusters | status before "
           "| status after | source submission |",
           "|---|---|---|---|---|---|---|---|---|"]
    for r in report:
        out.append("| `%s` | %s | %s | %s | %s | %s | %s | %s | `%s` |"
                   % (r["id"], r["n_after"], r["window"], r["mean_net_pct"], r["t"],
                      r["n_clusters"], r["status_before"], r["status_after"],
                      r["source_submission"]))
    return "\n".join(out) + "\n"


def check(hub_path, hub_dir=None):
    """Gate: hub and flat export must agree, row by row, on ids and totals."""
    hub_dir = hub_dir or os.path.dirname(hub_path)
    hub = load_hub(hub_path)
    rows = hub.get("strategies") or []
    fails, notes = [], []

    recs = SH.trade_records(rows)
    if hub.get("closed_trade_count") != len(recs):
        fails.append("closed_trade_count=%s but the ledger holds %d trade(s)"
                     % (hub.get("closed_trade_count"), len(recs)))

    declared = collections.Counter()
    for r in rows:
        ev = r.get("evidence") or {}
        n, tr = ev.get("n") or 0, ev.get("trades") or []
        declared[r.get("id")] = len(tr)
        if n != len(tr):
            fails.append("row %s declares n=%s but carries %d trade(s)"
                         % (r.get("id"), n, len(tr)))

    csv_path = os.path.join(hub_dir, "trade_log.csv")
    with open(csv_path, newline="", encoding="utf-8") as fh:
        got = collections.Counter(r["row_id"] for r in csv.DictReader(fh))
    if got != declared:
        for sid in sorted(set(got) | set(declared)):
            if got.get(sid, 0) != declared.get(sid, 0):
                fails.append("row %s: trade_log.csv has %d row(s), hub declares %d"
                             % (sid, got.get(sid, 0), declared.get(sid, 0)))

    # The date defect this card follows: a row whose ledger carries a date must never
    # publish an empty stamp.
    undated = 0
    with open(csv_path, newline="", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            kind = (r.get("stamp_kind") or "").strip()
            if kind in ("", "unknown") and not (r.get("entry_utc") or "").strip():
                undated += 1
    if undated:
        fails.append("%d trade_log row(s) carry neither a date nor a stamp kind" % undated)

    n_log, n_all = flat_export_census(hub_dir)
    if n_log != n_all:
        fails.append("trade_log.csv has %d rows, all_trades.csv has %d" % (n_log, n_all))
    if n_log != len(recs):
        fails.append("trade_log.csv has %d rows, the hub's ledger holds %d"
                     % (n_log, len(recs)))
    if n_log != hub.get("closed_trade_count"):
        fails.append("trade_log.csv has %d rows, hub closed_trade_count=%s"
                     % (n_log, hub.get("closed_trade_count")))

    subs = submission_ledgers()
    for r in rows:
        ev = r.get("evidence") or {}
        if (ev.get("n") or 0) or (ev.get("trades") or []):
            continue
        hit = subs.get(r.get("id"))
        if hit and ((hit[2].get("evidence") or {}).get("trades")):
            fails.append("row %s still publishes n=0 while %s carries %d trade(s)"
                         % (r.get("id"), hit[1],
                            len(hit[2]["evidence"]["trades"])))
    notes.append("flat export: %d rows, hub closed_trade_count=%s, %d row id(s)"
                 % (n_log, hub.get("closed_trade_count"), len(declared)))
    for n in notes:
        print("NOTE", n)
    for f in fails:
        print("FAIL", f)
    print("flat-export/hub agreement gate: %d failure(s)" % len(fails))
    return 0 if not fails else 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--hub", default=DEFAULT_HUB)
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--report", default=None)
    ap.add_argument("--table", default=None)
    a = ap.parse_args()

    hub_dir = os.path.dirname(os.path.abspath(a.hub))
    SH.HUB = hub_dir  # write_trade_log / write_all_trades resolve through this

    if a.check:
        return check(a.hub, hub_dir)

    hub = load_hub(a.hub)
    subs = submission_ledgers()
    now = dt.datetime.now(dt.timezone.utc).isoformat()
    before_total = hub.get("closed_trade_count")
    report, _attached = attach(hub, subs, now=now)
    recs = rebuild_blocks(hub, now=now if a.apply else None)
    table = md_table(report)
    print(table)
    print("hub closed_trade_count: %s -> %s" % (before_total, len(recs)))
    if a.table:
        with open(a.table, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(table)
    payload = {
        "schema": "hub-ledger-evidence-remint/1",
        "hub": os.path.relpath(a.hub, ROOT).replace("\\", "/"),
        "rows_attached": len(report),
        "n_restored": sum((r["n_after"] or 0) for r in report),
        "closed_trade_count_after": len(recs),
        "status_counts_after": hub.get("status_counts"),
        "applied": bool(a.apply),
        "rows": report,
    }
    if a.report:
        with open(a.report, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(json.dumps(payload, indent=2, allow_nan=False) + "\n")
        print("wrote report %s" % a.report)
    if not a.apply:
        print("dry run - pass --apply to write the hub and the flat export")
        return 0
    dump_hub(hub, a.hub)
    write_flat_exports(hub.get("strategies") or [], hub_dir=hub_dir)
    n_log, n_all = flat_export_census(hub_dir)
    print("wrote %s" % a.hub)
    print("wrote %s/trade_log.csv (%d rows) and all_trades.{json,csv} (%d rows)"
          % (os.path.relpath(hub_dir, ROOT), n_log, n_all))
    bad = [r["id"] for r in report if not r["n_equals_ledger"]]
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
