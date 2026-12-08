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

One ladder, not two
-------------------
The rung this tool reports is `strategy_hub.ladder_of()` - the SAME function the
hub uses to re-apply its own published ladder - not `ladder()` called raw. The
raw ladder is not the policy the hub implements:

* FORWARD/PROVEN are capped at CANDIDATE on BACKTEST evidence (a bar replay was
  not validated ahead of the data), a `family-proxy` measurement is capped at
  OBSERVE, and a forward ledger outranks the backtest one;
* PROVEN's hurdle is the BOARD's multiplicity count, `trial_hurdle(TRIAL_COUNT)`
  (~3.30 over 233 rows). A fresh process has `TRIAL_COUNT == 0`, which floors the
  hurdle at 3.0, so an unbound tool invents PROVEN rows the generator cannot
  publish. `bind_board_trial_count()` binds it from the hub before any ladder
  read.

Earlier revisions called `ladder()` directly and compared the result to the
published STATUS, so the report claimed 73 "ladder rung changes" on rows whose
`t` never moved - every one of them a row the generator had already capped or
was already holding at OBSERVE by the DSR/PBO/OOS gates. `t` unchanged means the
rung cannot legitimately move; the report now separates the two:
`ladder_rung_published -> ladder_rung_t_only` is the rung movement, and
`status_held_by` names the gate that keeps the published label below the rung.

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


_UNSET = object()


def bind_board_trial_count(rows):
    """Bind THIS board's multiplicity count before any ladder read.

    `strategy_hub.ladder()` takes its PROVEN hurdle from
    `trial_hurdle(TRIAL_COUNT)`. The generator binds TRIAL_COUNT while it
    reclassifies the board; a fresh process starts at 0, `trial_hurdle(0) == 0`
    and `max(3.0, 0)` silently publishes the retired fixed-3.0 threshold. Over
    this board that is 3.00 instead of 3.30, which is enough to invent a PROVEN
    rung on statistics the generator never promotes.

    The count is taken from the hub itself - the rows carrying a ledger, and the
    `dsr_trials` the generator stamped on them - so the ladder and the DSR gate
    are scored against the same number of trials.
    """
    carried = [int((r.get("evidence") or {}).get("dsr_trials") or 0) for r in rows]
    board = sum(1 for r in rows if ((r.get("evidence") or {}).get("trades") or []))
    SH.TRIAL_COUNT = max(int(SH.TRIAL_COUNT or 0), board, max(carried or [0]))
    return SH.TRIAL_COUNT, max(3.0, SH.trial_hurdle(SH.TRIAL_COUNT))


def ladder_rung(row, t=_UNSET, n=_UNSET, mean=_UNSET):
    """The rung the GENERATOR's ladder + caps publish for these statistics.

    Delegates to `strategy_hub.ladder_of()` - the function the hub itself uses to
    re-apply its published ladder - so the tier cap, the family-proxy cap, the
    forward-ledger precedence and the multiplicity hurdle cannot drift between
    this tool and the generator. `ladder()` called raw is a different policy and
    reported 73 rung moves on rows whose `t` never changed.

    The row's own `falsifier_state` is removed from the probe: the caller
    re-evaluates the kill switch from the reminted t and reports it separately,
    exactly as the pipeline runs the ladder before `apply_falsifiers()`.
    """
    probe = dict(row)
    probe.pop("falsifier_state", None)
    ev = dict(row.get("evidence") or {})
    if t is not _UNSET:
        ev["t"] = t
    if n is not _UNSET:
        ev["n"] = n
    if mean is not _UNSET:
        ev["mean_net_pct"] = mean
    probe["evidence"] = ev
    return SH.ladder_of(probe)


def t_dependent_status(row, tb):
    """Status a t-only re-rank would produce. NOT applied by this tool.

    Mirrors the t-dependent part of the pipeline: the ladder rung (through the
    generator's own `ladder_of`), the falsifier kill switch, and the 'no
    admissible t' cap. The PBO/DSR gate, the out-of-sample split, evidence
    hygiene and the forward pass are NOT re-run, so this is a lower bound on the
    demotions and an upper bound on the promotions.
    """
    ev = row.get("evidence") or {}
    n = tb.get("n") or ev.get("n") or 0
    mean = tb.get("mean_net_pct", ev.get("mean_net_pct"))
    pf = ev.get("pf")
    t = tb.get("t_exact")
    rung = ladder_rung(row, t=t, n=n, mean=mean) if n else None
    trig, why, note = SH.falsifier_check(
        row, n, mean, tb.get("t"), pf,
        (row.get("benchmark") or {}).get("excess_ann_pct"))
    status = rung
    if trig:
        status = "ELIMINATED"
    elif t is None and status == "ACCUMULATING":
        status = "OBSERVE"
    return status, rung, ("TRIGGERED: " + why) if trig else (note or "")


def status_held_by(row, rung):
    """Name the gate that keeps the published status below this rung.

    A rung is not a verdict: the DSR/PBO gate, the out-of-sample split, the
    staleness pass and the quarantine registry all run after the ladder. Saying
    'the rung moved' when the only difference is a gate doing its job is what
    turned 2 real rung movements into 86 reported ones.
    """
    st = str(row.get("status") or "")
    if st == str(rung or ""):
        return None
    note = str(row.get("status_note") or row.get("status_source") or "")
    for probe, label in (("deflated Sharpe", "DSR gate"),
                         ("pbo", "PBO gate"),
                         ("out-of-sample", "out-of-sample split"),
                         ("holdout", "out-of-sample split"),
                         ("withdrawn", "withdrawal"),
                         ("no closed trade", "staleness retirement"),
                         ("falsifier", "falsifier kill switch"),
                         ("proxy measurement", "family-proxy cap"),
                         ("too few to judge", "sample floor"),
                         ("quarantin", "quarantine registry")):
        if probe in note.lower():
            return "%s: %s" % (label, note[:110])
    return note[:110] or "held by a gate below the ladder"


def remint(hub, apply=False, verbose=True):
    rows = hub.get("strategies") or []
    _trials, _hurdle = bind_board_trial_count(rows)
    if verbose:
        print("multiplicity: TRIAL_COUNT=%d, PROVEN hurdle t>=%.2f"
              % (_trials, _hurdle))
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
        # The same ladder at the PUBLISHED statistics: a rung move is a real
        # movement only if this differs from the rung the reminted t produces.
        rung_before = ladder_rung(row)
        pred, rung, fals = t_dependent_status(row, tb)
        rung_moved = rung != rung_before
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
            "ladder_rung_published": rung_before,
            "ladder_rung_t_only": rung,
            "rung_moves_t_only": rung_moved,
            "status_t_only": pred,
            "status_held_by": status_held_by(row, rung),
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
        print("ladder rung changes (t-only, generator ladder): %d"
              % sum(1 for r in report_rows if r["rung_moves_t_only"]))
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
           "| ladder rung before -> after | rung moved? |",
           "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in sorted(cluster, key=lambda x: -(x["n"] or 0)):
        out.append("| `%s` | %s | %s | %s -> %s | %s | %s | %s | %s | %s | %s | %s -> %s | %s |"
                   % (r["id"], r["n"], r["distinct_entry_dates"],
                      f(r["n_clusters_before"]), f(r["n_clusters_after"]),
                      f(r["t_before"]), f(r["t_after"]), r["t_source_after"],
                      f(r["t_iid_before"]), f(r["t_iid_after"]),
                      r["status_published"],
                      f(r.get("ladder_rung_published")), f(r["ladder_rung_t_only"]),
                      "**yes**" if r["rung_moves_t_only"] else "no"))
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
        "schema": "cluster-count-remint/2",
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
        "multiplicity": {"trial_count": SH.TRIAL_COUNT,
                         "proven_hurdle": round(max(3.0, SH.trial_hurdle(SH.TRIAL_COUNT)), 4)},
        # A rung move: the same ladder reads differently at the reminted t.
        "ladder_rung_changes_t_only": [r["id"] for r in report_rows
                                       if r["rung_moves_t_only"]],
        # NOT a rung move: the published label sits below the rung because a
        # later gate (DSR/PBO/OOS/staleness/quarantine) holds it there. Kept as
        # its own key so a reader cannot mistake gate behaviour for drift.
        "status_below_rung_t_only": [
            {"id": r["id"], "published": r["status_published"],
             "rung": r["ladder_rung_t_only"], "held_by": r["status_held_by"]}
            for r in report_rows
            if r["ladder_rung_t_only"] and r["status_published"] != r["ladder_rung_t_only"]],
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
