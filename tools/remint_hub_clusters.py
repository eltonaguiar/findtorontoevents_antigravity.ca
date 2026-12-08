#!/usr/bin/env python3
"""Re-mint the entry-date cluster statistics on already-published hub rows.

Why this exists
---------------
`clustered_stats()` did not read the `entry_date` key family, so every ledger
stamped `entry_date` collapsed into one empty-day bucket: 24 published rows
reported `n_clusters=1` while spanning up to 361 distinct dates, carried
`t=None`, and were barred from ranking (3,145 trades, 3.0 % of the board).

Re-running the full generator on a workstation is not a valid repair - without
the gitignored PBO artifact and the canonical panels it caps every CANDIDATE and
re-writes ~160 rows' benchmarks (see strategy-hub-maintenance). This tool instead
applies `strategy_hub.cluster_t_block()` to the rows already in the published
hub: exactly the code path the next faithful regen will use, over the trades the
hub already holds.

It deliberately does NOT re-rank. Statuses are left byte-identical; the report
shows what a t-dependent re-rank WOULD say (ladder + falsifier kill switch only)
so a reviewer can see the consequence of the fix before anyone applies it.

Usage
-----
    python tools/remint_hub_clusters.py                  # report only (dry run)
    python tools/remint_hub_clusters.py --apply          # write the hub
    python tools/remint_hub_clusters.py --check          # gate: exit 1 on defect
    python tools/remint_hub_clusters.py --report path.json --table path.md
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

# The only evidence keys this tool is allowed to move. Anything else changing is
# a regression in the tool, not in the data.
PUBLISHED_KEYS = ("n", "mean_net_pct", "t", "t_iid", "t_iid_suppressed",
                  "t_source", "n_clusters", "distinct_entry_dates",
                  "design_effect", "t_overlap", "n_overlap", "mean_overlap",
                  "overlap_factor", "hold_days", "t_clustered_published")


def load_hub(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def dump_hub(payload, path):
    text = json.dumps(payload, indent=2, allow_nan=False)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text if text.endswith("\n") else text + "\n")
    os.replace(tmp, path)


def distinct_entry_dates(trades):
    """Distinct dates over the ledger's own date families.

    Computed independently of the clustering path, so it can falsify it.
    """
    seen = set()
    undated = 0
    for t in trades or []:
        k = next((k for k in SH._HUB_DAY_KEYS if t.get(k)), None)
        if k:
            seen.add(str(t[k])[:10])
        else:
            undated += 1
    return len(seen), undated


def t_dependent_status(row, tb):
    """Status a t-only re-rank would produce. NOT applied by this tool.

    Mirrors the t-dependent part of the pipeline: the ladder rung, the
    falsifier kill switch, and the 'no admissible t' cap. The PBO/DSR gate, the
    out-of-sample split, evidence hygiene and the forward pass are NOT re-run,
    so this is a lower bound on the demotions and an upper bound on the
    promotions.
    """
    ev = row.get("evidence") or {}
    n = ev.get("n") or 0
    mean = ev.get("mean_net_pct")
    pf = ev.get("pf")
    t = tb.get("t_exact")
    rung = SH.ladder(n, mean, t, pf) if n else None
    trig, why, note = SH.falsifier_check(
        row, n, mean, tb.get("t"), pf,
        (row.get("benchmark") or {}).get("excess_ann_pct"))
    status = rung
    if trig:
        status = "ELIMINATED"
    elif t is None and status == "ACCUMULATING":
        status = "OBSERVE"
    return status, rung, ("TRIGGERED: " + why) if trig else (note or "")


def remint(hub, apply=False, verbose=True):
    rows = hub.get("strategies") or []
    report_rows = []
    violations = []
    touched = 0
    iid_suppressed = 0

    for row in rows:
        ev = row.get("evidence") or {}
        trades = ev.get("trades") or []
        if not trades:
            continue
        rid = row.get("id")
        before = {k: ev.get(k) for k in PUBLISHED_KEYS}
        tb = SH.cluster_t_block(trades, row_id=rid)
        dates, undated = distinct_entry_dates(trades)
        if (tb.get("n_clusters") or 0) <= 1 and dates > 1:
            violations.append({"id": rid, "n_clusters": tb.get("n_clusters"),
                               "distinct_entry_dates": dates})
        after = dict(tb)
        after.pop("day_source", None)
        after.pop("t_exact", None)
        after.pop("t_clustered", None)
        delta = {k: [before.get(k), after.get(k)] for k in PUBLISHED_KEYS
                 if before.get(k) != after.get(k)}
        if not delta:
            continue
        touched += 1
        pred, rung, fals = t_dependent_status(row, tb)
        # What the fix actually changes for a REVIEWER: a kill switch that could
        # not be read now reads (and passes or fires), or a row the pipeline
        # would now demote. A ladder rung that moves while a different gate
        # (OOS split, withdrawal, retirement) holds the status is NOT a flip and
        # must not be reported as one.
        _pub = str(row.get("falsifier_state") or "")
        _was_trig = _pub.startswith("TRIGGERED")
        _now_trig = fals.startswith("TRIGGERED")
        _fired_new = _now_trig and not _was_trig
        _untestable = "NOT TESTABLE" in _pub
        if _fired_new and row.get("status") != "ELIMINATED":
            flip = "demote: falsifier now fires"
        elif _fired_new:
            flip = "none (already ELIMINATED; kill switch now fires too)"
        elif _untestable and not _now_trig:
            flip = "kill switch now evaluable (passes)"
        else:
            flip = "none (status held by another gate)"
        if after.get("t_iid") is None and before.get("t_iid") is not None:
            iid_suppressed += 1
        report_rows.append({
            "id": rid,
            "n": tb.get("n"),
            "distinct_entry_dates": dates,
            "undated_trades": undated,
            "n_clusters_before": before.get("n_clusters"),
            "n_clusters_after": tb.get("n_clusters"),
            "design_effect_before": before.get("design_effect"),
            "design_effect_after": tb.get("design_effect"),
            "t_before": before.get("t"),
            "t_after": tb.get("t"),
            "t_source_after": tb.get("t_source"),
            "t_iid_before": before.get("t_iid"),
            "t_iid_after": tb.get("t_iid"),
            "t_iid_suppressed": tb.get("t_iid_suppressed"),
            "status_published": row.get("status"),
            "status_source_published": row.get("status_source"),
            "falsifier_state_published": row.get("falsifier_state"),
            "ladder_rung_t_only": rung,
            "status_t_only": pred,
            "verdict_moves_t_only": pred != row.get("status"),
            "flip_kind": flip,
            "falsifier_t_only": fals,
            "changed_keys": sorted(delta),
        })
        if apply:
            for k in PUBLISHED_KEYS:
                if k in after:
                    ev[k] = after[k]
                elif k in ev and k == "t_iid_suppressed":
                    ev.pop(k, None)
            # an overlap block that no longer applies must not linger
            for k in ("t_overlap", "n_overlap", "mean_overlap",
                      "overlap_factor", "hold_days", "t_clustered_published"):
                if k not in after:
                    ev.pop(k, None)
            if (not flip.startswith("none")) or ("NOT TESTABLE" in _pub
                                                 and fals.startswith("TRIGGERED")):
                ev["falsifier_state_stale"] = (
                    "t re-minted from the ledger's own entry dates; the published "
                    "falsifier_state predates it and is NOT re-evaluated in this "
                    "commit (re-rank deferred for review - see "
                    "docs/strategy_hub/cluster_count_recompute.json)")
            row["evidence"] = ev

    if verbose:
        print("rows with a ledger: %d" % sum(
            1 for r in rows if ((r.get("evidence") or {}).get("trades"))))
        print("rows reminted: %d" % touched)
        print("rows whose t_iid is now withheld (n<30): %d" % iid_suppressed)
        print("invariant violations: %d" % len(violations))
        for v in violations:
            print("  ERROR %s: n_clusters=%s but %s distinct entry dates"
                  % (v["id"], v["n_clusters"], v["distinct_entry_dates"]))
    return report_rows, violations


def md_table(report_rows):
    def f(v):
        return "-" if v is None else str(v)

    cluster = [r for r in report_rows
               if r["n_clusters_before"] != r["n_clusters_after"]
               or r["t_before"] != r["t_after"]]
    withheld = [r for r in report_rows
                if r not in cluster and r["t_iid_before"] != r["t_iid_after"]]
    flips = [r for r in report_rows
             if not r["flip_kind"].startswith("none")]
    out = ["### Review flips", ""]
    if flips:
        out += ["| id | published status | published falsifier state "
                "| with fixed t | kind |", "|---|---|---|---|---|"]
        for r in flips:
            out.append("| `%s` | %s | %s | %s | %s |"
                       % (r["id"], r["status_published"],
                          str(r["falsifier_state_published"])[:70].replace("|", "/"),
                          str(r["falsifier_t_only"])[:70].replace("|", "/"),
                          r["flip_kind"]))
    else:
        out.append("_none_")
    out += ["", "### Cluster repair (n_clusters and t move)", "",
           "| id | n | distinct dates | n_clusters | t before | t after "
           "| t_source after | t_iid before | t_iid after | status (unchanged) "
           "| t-only re-rank | moves? |",
           "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in sorted(cluster, key=lambda x: -(x["n"] or 0)):
        out.append("| `%s` | %s | %s | %s -> %s | %s | %s | %s | %s | %s | %s | %s | %s |"
                   % (r["id"], r["n"], r["distinct_entry_dates"],
                      f(r["n_clusters_before"]), f(r["n_clusters_after"]),
                      f(r["t_before"]), f(r["t_after"]), r["t_source_after"],
                      f(r["t_iid_before"]), f(r["t_iid_after"]),
                      r["status_published"], f(r["status_t_only"]),
                      "**yes**" if r["verdict_moves_t_only"] else "no"))
    out += ["", "### t_iid withheld only (n < 30; t and status unchanged)", "",
            "| id | n | t | t_iid before | t_iid after | status (unchanged) |",
            "|---|---|---|---|---|---|"]
    for r in sorted(withheld, key=lambda x: -(x["n"] or 0)):
        out.append("| `%s` | %s | %s | %s | %s (withheld) | %s |"
                   % (r["id"], r["n"], f(r["t_after"]), f(r["t_iid_before"]),
                      f(r["t_iid_after"]), r["status_published"]))
    return "\n".join(out) + "\n"


def check(hub):
    """Gate: zero rows with n_clusters == 1 over several distinct dates."""
    bad = []
    n_rows = 0
    for row in hub.get("strategies") or []:
        ev = row.get("evidence") or {}
        trades = ev.get("trades") or []
        if not trades:
            continue
        n_rows += 1
        dates, undated = distinct_entry_dates(trades)
        k = ev.get("n_clusters")
        try:
            SH.assert_cluster_invariant(row.get("id"), k, dates,
                                        ev.get("n") or 0, undated)
        except SH.ClusterInvariantError as exc:
            bad.append(str(exc))
            continue
        if k is not None and dates and k != dates + (1 if undated else 0):
            bad.append("row %s: n_clusters=%s but %s distinct entry dates"
                       % (row.get("id"), k, dates))
    for b in bad:
        print("FAIL", b)
    print("cluster-count gate: %d violation(s) over %d row(s) with a ledger"
          % (len(bad), n_rows))
    return 0 if not bad else 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--hub", default=DEFAULT_HUB)
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--report", default=None)
    ap.add_argument("--table", default=None)
    a = ap.parse_args()

    hub = load_hub(a.hub)
    if a.check:
        return check(hub)

    report_rows, violations = remint(hub, apply=a.apply)
    table = md_table(report_rows)
    print(table)
    if a.table:
        with open(a.table, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(table)
    payload = {
        "schema": "cluster-count-remint/1",
        "hub": os.path.relpath(a.hub, ROOT).replace("\\", "/"),
        "generated_at_hub": hub.get("generated_at"),
        "rows_reminted": len(report_rows),
        "rows_t_iid_withheld": sum(1 for r in report_rows
                                   if r["t_iid_after"] is None
                                   and r["t_iid_before"] is not None),
        "rows_n_clusters_changed": sum(
            1 for r in report_rows
            if r["n_clusters_before"] != r["n_clusters_after"]),
        "rows_with_t_gained": sum(1 for r in report_rows
                                  if r["t_before"] is None
                                  and r["t_after"] is not None),
        "ladder_rung_changes_t_only": [r["id"] for r in report_rows
                                       if r["verdict_moves_t_only"]],
        "review_flips": [{"id": r["id"], "kind": r["flip_kind"]}
                         for r in report_rows
                         if not r["flip_kind"].startswith("none")],
        "invariant_violations": violations,
        "applied": bool(a.apply),
        "rows": report_rows,
    }
    if a.report:
        with open(a.report, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(json.dumps(payload, indent=2, allow_nan=False) + "\n")
        print("wrote report %s" % a.report)
    if a.apply:
        dump_hub(hub, a.hub)
        print("wrote %s" % a.hub)
    return 1 if violations else 0


if __name__ == "__main__":
    sys.exit(main())
