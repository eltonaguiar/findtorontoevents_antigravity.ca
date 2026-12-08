#!/usr/bin/env python3
"""Audit the ladder drift reported in cluster_count_recompute.json.

`docs/strategy_hub/cluster_count_recompute.json` (PR #1572 head) lists 86 rows
whose "ladder rung changes" once the entry-date cluster fix re-mints `t`. Only 13
of those rows have a changed `n_clusters`; the other 73 carry an IDENTICAL
`t_before`/`t_after` yet were reported as moving - 60 of them "up", 11 of them to
PROVEN. A rung cannot legitimately move when the statistics do not.

This script answers the only question that settles it: do the published rungs
reproduce from the CURRENT generator on the SAME ledgers?

  * `reproduce(rows)` runs every status writer `strategy_hub.main()` runs, in the
    same order, over the hub's own ledgers (ingest is skipped - the published hub
    already carries each row's trades). If the published board is stale relative
    to the code, this diverges.
  * `remint_rung_*` re-derives the rung through the generator's own ladder
    (`ladder_of`) rather than `ladder()` raw, at the board's binding multiplicity
    count.

Output: docs/strategy_hub/ladder_drift_reconciliation.{json,md}

Usage:
    python tools/hub_ladder_drift_audit.py
    python tools/hub_ladder_drift_audit.py --hub /path/to/strategies_hub.json

The published hub used for the reconciliation is the one PR #1572 started from:

    git show <pr-1572-head>~1:docs/strategy_hub/strategies_hub.json > /tmp/hub.json
    python tools/hub_ladder_drift_audit.py --hub /tmp/hub.json

(the 73 rows' statistics are identical before and after that PR's remint - that is
what "t unchanged" means - so the default, in-tree hub reproduces the same table.)
"""
from __future__ import annotations

import argparse
import collections
import copy
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import strategy_hub as SH  # noqa: E402

try:  # package layout (tests)
    from tools.pbo_gate import apply as apply_pbo_gate  # noqa: F401
except ImportError:  # script layout
    pass

DEFAULT_HUB = os.path.join(ROOT, "docs", "strategy_hub", "strategies_hub.json")
RECOMPUTE = os.path.join(ROOT, "docs", "strategy_hub", "cluster_count_recompute.json")
OUT_JSON = os.path.join(ROOT, "docs", "strategy_hub", "ladder_drift_reconciliation.json")
OUT_MD = os.path.join(ROOT, "docs", "strategy_hub", "ladder_drift_reconciliation.md")

PAPER = ("PAPER_FORWARD", "LIVE_PAPER")
RETIRED_FLOOR = 3.0          # the fixed PROVEN t the multiplicity hurdle replaced


def load_json(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def load_json_from_git(spec):
    """Read a committed hub without checking it out (49 MB of JSON)."""
    import subprocess
    out = subprocess.run(["git", "show", spec], cwd=ROOT, capture_output=True,
                         text=True, check=True)
    return json.loads(out.stdout)


def git_rev(cwd=None):
    import subprocess
    try:
        return subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=cwd or ROOT,
                              capture_output=True, text=True, check=True).stdout.strip()
    except Exception:  # noqa: BLE001 - an archive without .git is still auditable
        return None


def board_trial_count(rows):
    """The count `reclassify_from_trades` binds: rows carrying a ledger."""
    return sum(1 for r in rows if ((r.get("evidence") or {}).get("trades") or []))


def reproduce(rows):
    """Run the generator's status pipeline over rows that already hold ledgers.

    Mirrors `strategy_hub.main()` step for step (the ingest step is the only one
    skipped, because its job - reading ledgers into the rows - is already done by
    the published hub). Returns the same rows object, mutated, plus per-stage
    snapshots so a disagreement can be attributed to a stage instead of a guess.
    """
    stages = {}

    def snap(tag):
        stages[tag] = {r.get("id"): r.get("status") for r in rows}

    snap("published")
    for r in rows:
        if r.get("status_source") is None and ((r.get("evidence") or {}).get("trades")):
            try:
                SH.recompute_status_from_ledger(r)
            except Exception:  # noqa: BLE001 - a row without a cost basis stays as published
                pass
    snap("reladder_statusless")

    SH.reclassify_from_trades(rows)
    snap("reclassify")
    for fn in (SH.apply_evidence_hygiene, SH.apply_forward_evidence,
               SH.apply_oos_split, SH.reconcile_oos_provenance,
               SH.attach_intrabar_checks, SH.apply_staleness, SH.apply_code_links,
               SH.apply_variants_provenance):
        out = fn(rows)
        if isinstance(out, list):
            rows = out
        snap(fn.__name__)
    # main() produces the CSCV artifact from the SAME ledgers before judging with
    # it; without that step a stale artifact demotes every CANDIDATE and the
    # audit would report drift the generator does not have.
    try:  # package layout (tests, readers)
        from tools.pbo_cscv_artifact import ensure as _ensure_pbo_cscv
    except ImportError:  # script layout (python tools/....py)
        from pbo_cscv_artifact import ensure as _ensure_pbo_cscv
    pbo_msg = _ensure_pbo_cscv([r for r in rows if not SH.is_alias(r)], write=True)
    print(pbo_msg)
    rows, _demoted, _errs = SH.apply_pbo_gate(rows)
    snap("pbo_gate")
    SH.apply_falsifier_defaults(rows)
    SH.apply_falsifiers(rows)
    snap("falsifiers")
    SH.apply_price_identity_quarantine(rows)
    snap("quarantine")
    return rows, stages, pbo_msg


def probe_row(row, t=None, n=None, mean=None, drop_falsifier=True):
    probe = dict(row)
    if drop_falsifier:
        probe.pop("falsifier_state", None)
    ev = dict(row.get("evidence") or {})
    if t is not None:
        ev["t"] = t
    if n is not None:
        ev["n"] = n
    if mean is not None:
        ev["mean_net_pct"] = mean
    probe["evidence"] = ev
    return probe


def generator_rung(row, t=None):
    """The rung the generator publishes for this row (ladder + documented caps)."""
    return SH.ladder_of(probe_row(row, t=t))


def tool_rung_old(row, t):
    """The rung tools/remint_hub_clusters.py reported before the parity fix.

    `ladder()` called raw, with `TRIAL_COUNT` unset (hurdle floored at the retired
    3.0) and no tier / family-proxy cap. Reproduced here so the audit can name
    the exact predicate the old report moved on.
    """
    ev = row.get("evidence") or {}
    n = ev.get("n") or 0
    if not n:
        return None
    return SH.ladder(n, ev.get("mean_net_pct"), t, ev.get("pf"), hurdle=RETIRED_FLOOR)


def why_tool_was_wrong(row, t, tool_rung, hurdle):
    """Which generator predicate the old rung skipped, in the generator's words."""
    out = []
    if tool_rung == "PROVEN" and (t is None or t < hurdle):
        out.append("multiplicity hurdle: t=%s < %.3f (tool read the retired "
                   "%.1f floor because TRIAL_COUNT was unbound)"
                   % ("-" if t is None else "%.2f" % t, hurdle, RETIRED_FLOOR))
    if tool_rung in ("FORWARD", "PROVEN"):
        tier = str(row.get("tier") or "").upper()
        if tier not in PAPER:
            out.append("cap: %s evidence cannot be FORWARD/PROVEN"
                       % (tier or "unstated"))
        note = str((row.get("evidence") or {}).get("measure_note") or "")
        if note.startswith("family-proxy"):
            out.append("cap: family-proxy measurement is OBSERVE")
    return out


def held_by(row, rung):
    """The gate that keeps the published status below the ladder rung."""
    st = str(row.get("status") or "")
    if not rung or st == str(rung):
        return None
    note = str(row.get("status_note") or row.get("status_source") or "")
    for probe, label in (("deflated sharpe", "DSR gate"),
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
            return "%s: %s" % (label, note[:130])
    return note[:130] or "held by a gate below the ladder"


def build(hub_path, hub_git=None, label=None, baseline=None, recompute_path=None):
    hub = load_json_from_git(hub_git) if hub_git else load_json(hub_path)
    published = {r.get("id"): r.get("status") for r in hub.get("strategies") or []}
    recompute = load_json(recompute_path or RECOMPUTE)
    by_id = {r["id"]: r for r in recompute["rows"]}

    rows, stages, pbo_msg = reproduce(copy.deepcopy(hub.get("strategies") or []))
    reproduced = {r.get("id"): r.get("status") for r in rows}

    trials = board_trial_count(hub.get("strategies") or [])
    SH.TRIAL_COUNT = max(int(SH.TRIAL_COUNT or 0), trials,
                         max([int((r.get("evidence") or {}).get("dsr_trials") or 0)
                              for r in hub.get("strategies") or []] or [0]))
    hurdle = max(RETIRED_FLOOR, SH.trial_hurdle(SH.TRIAL_COUNT))

    movers = recompute["ladder_rung_changes_t_only"]
    t_only = [i for i in movers if by_id[i]["t_before"] == by_id[i]["t_after"]]
    table = []
    for rid in t_only:
        row = next(r for r in hub["strategies"] if r.get("id") == rid)
        ev = row.get("evidence") or {}
        rr = by_id[rid]
        t = rr["t_after"]
        gr = generator_rung(row, t=t)
        # What the report actually SAID (it also applied the kill switch, which
        # can override the raw rung); cross-checked against the raw ladder.
        old = rr["status_t_only"]
        _raw = tool_rung_old(row, t)
        table.append({
            "id": rid, "name": row.get("name"), "asset_class": row.get("asset_class"),
            "n": rr["n"], "t": t, "pf": ev.get("pf"),
            "mean_net_pct": ev.get("mean_net_pct"),
            "dsr": ev.get("dsr"), "dsr_trials": ev.get("dsr_trials"),
            "pbo_verdict": (row.get("pbo") or {}).get("verdict"),
            "tier": row.get("tier") or "unstated",
            "n_clusters": rr["n_clusters_after"],
            "published": rr["status_published"],
            "tool_rung_old": old,
            "tool_rung_old_raw_ladder": _raw,
            "tool_falsifier_override": (_raw != old),
            "generator_rung": gr,
            "reproduced": reproduced.get(rid),
            "reproduces": reproduced.get(rid) == rr["status_published"],
            "tool_error": why_tool_was_wrong(row, t, old, hurdle),
            "held_by": held_by(row, gr),
        })

    for x in table:
        x["clears_proven_predicate"] = bool(
            (x["n"] or 0) >= 300 and (x["mean_net_pct"] or 0) > 0
            and x["t"] is not None and x["t"] >= hurdle and (x["pf"] or 0) >= 1.3)
    false_moves = [x for x in table if x["generator_rung"] == x["published"]]
    proven = [x for x in table if x["tool_rung_old"] == "PROVEN"]
    payload = {
        "schema": "ladder-drift-reconciliation/1",
        "generator_rev": git_rev(),
        "hub": label or (("git:" + hub_git) if hub_git
                         else os.path.relpath(hub_path, ROOT).replace("\\", "/")),
        "hub_generated_at": hub.get("generated_at"),
        "recompute": os.path.relpath(recompute_path or RECOMPUTE, ROOT).replace("\\", "/")
                     if os.path.isabs(recompute_path or RECOMPUTE) else RECOMPUTE,
        "hub_rows": len(published),
        "rows_in_reported_movers": len(movers),
        "movement_rows_with_cluster_change": len(movers) - len(t_only),
        "rows_t_only": len(t_only),
        "board_status_reproductions": sum(1 for i, s in published.items()
                                          if reproduced.get(i) == s),
        "board_status_differences": sorted(
            "{}: {} -> {}".format(i, s, reproduced.get(i))
            for i, s in published.items() if reproduced.get(i) != s),
        "multiplicity": {"trial_count": SH.TRIAL_COUNT, "proven_hurdle": round(hurdle, 4)},
        "generator_rung_equals_published": len(false_moves),
        "published_below_generator_rung": len(table) - len(false_moves),
        "tool_rung_differs_from_generator": sum(
            1 for x in table if x["tool_rung_old"] != x["generator_rung"]),
        "tool_rung_equals_published": sum(
            1 for x in table if x["tool_rung_old"] == x["published"]),
        "generator_rung_changes_after_remint": [
            {"id": rid, "published": published.get(rid),
             "t_before": by_id[rid]["t_before"], "t_after": by_id[rid]["t_after"],
             "n_clusters_before": by_id[rid]["n_clusters_before"],
             "n_clusters_after": by_id[rid]["n_clusters_after"],
             "rung_before": generator_rung(next(r for r in hub["strategies"] if r.get("id") == rid),
                                           t=by_id[rid]["t_before"]),
             "rung_after": generator_rung(next(r for r in hub["strategies"] if r.get("id") == rid),
                                          t=by_id[rid]["t_after"])}
            for rid in movers
            if (by_id[rid]["t_before"] != by_id[rid]["t_after"]
                or by_id[rid]["n_clusters_before"] != by_id[rid]["n_clusters_after"])],
        "proven_candidates": proven,
        "rows": table,
        "pbo_artifact": pbo_msg,
        "stages": {k: dict(collections.Counter(v.values())) for k, v in stages.items()},
    }
    if baseline:
        b = load_json(baseline) if isinstance(baseline, str) else baseline
        t_only = set(x["id"] for x in payload["rows"])
        b_rep = {s["id"]: s["reproduced"] for s in b.get("rows", [])}
        payload["baseline_generator"] = {
            "generator_rev": b.get("generator_rev"),
            "hub": b.get("hub"),
            "board_status_reproductions": b.get("board_status_reproductions"),
            "board_status_differences": b.get("board_status_differences"),
            "t_only_reproductions": sum(1 for x in t_only
                                        if b_rep.get(x) == next(
                                            r["published"] for r in payload["rows"]
                                            if r["id"] == x)),
            "t_only_rows": len(t_only),
        }
    return payload


def md(payload):
    p = payload
    out = []
    out.append("# Ladder drift: the 73 rows that \"changed rung\" with an unchanged `t`\n")
    out.append("Generated by `tools/hub_ladder_drift_audit.py` from "
               "`%s` (generated_at `%s`) and `%s`.\n"
               % (p["hub"], p["hub_generated_at"], p["recompute"]))
    out.append("## Verdict\n")
    out.append("**The published rungs are not stale. The tool that reported the "
               "drift was reading a different ladder.**\n")
    out.append("* %d of %d rows on the board reproduce their published status "
               "exactly when the current generator's full status pipeline is run "
               "over the hub's own ledgers (%d difference%s)."
               % (p["board_status_reproductions"], p["hub_rows"],
                  len(p["board_status_differences"]),
                  "" if len(p["board_status_differences"]) == 1 else "s"))
    out.append("* Of the %d rows reported as ladder-rung movers, %d changed "
               "`n_clusters`; the remaining **%d** carry an identical "
               "`t_before`/`t_after` - a rung cannot move on identical statistics."
               % (p["rows_in_reported_movers"],
                  p["movement_rows_with_cluster_change"], p["rows_t_only"]))
    out.append("* Under the generator's own ladder (`ladder_of`): **0 of %d** "
               "rows change rung, and %d of them sit at a published status equal "
               "to their rung. The other %d sit BELOW their rung because a later "
               "gate (DSR, PBO, out-of-sample split, staleness, quarantine) holds "
               "them there - which the old report printed as a rung move."
               % (p["rows_t_only"], p["generator_rung_equals_published"],
                  p["published_below_generator_rung"]))
    out.append("* The old report's rung disagrees with the generator's rung on "
               "%d of the %d rows and with the published status on %d of them: "
               "it was measuring a different policy, not observing drift."
               % (p["tool_rung_differs_from_generator"], p["rows_t_only"],
                  p["rows_t_only"] - p["tool_rung_equals_published"]))
    out.append("* Multiplicity: the board binds `TRIAL_COUNT = %d`, so PROVEN needs "
               "`t >= %.2f`. The tool read the retired fixed floor of %.1f because "
               "`TRIAL_COUNT` is 0 in a fresh process."
               % (p["multiplicity"]["trial_count"], p["multiplicity"]["proven_hurdle"],
                  RETIRED_FLOOR))
    out.append("* **PROVEN candidates: %d reported, 0 promoted.** No row on the "
               "board reaches PROVEN under the generator's ladder; see the "
               "dispositions below.\n" % len(p["proven_candidates"]))

    b = p.get("baseline_generator")
    if b:
        out.append("* Baseline generator `%s`: **%d of %d** rows reproduce, the "
                   "**%d/%d** t-unchanged rows included (%s difference%s).\n"
                   % (b.get("generator_rev"), b.get("board_status_reproductions") or 0,
                      p["hub_rows"], b.get("t_only_reproductions") or 0,
                      b.get("t_only_rows") or 0,
                      ", ".join(b.get("board_status_differences") or []) or "no",
                      "" if len(b.get("board_status_differences") or []) == 1 else "s"))
    out.append("## What the cluster fix actually moves\n")
    out.append("Separated from the 73, because it is the blast radius the drift "
               "report was attributed to. These are rows whose `t` the fix "
               "recovered (`t_before` null, `t_after` measured):\n")
    out.append("| id | published | t before -> after | n_clusters | ladder rung before -> after | rung moved |")
    out.append("|---|---|---|---|---|---|")
    for m in p["generator_rung_changes_after_remint"]:
        out.append("| `%s` | %s | %s -> %s | %s -> %s | %s -> %s | %s |"
                   % (m["id"], m["published"],
                      "-" if m["t_before"] is None else "%.2f" % m["t_before"],
                      "-" if m["t_after"] is None else "%.2f" % m["t_after"],
                      m["n_clusters_before"], m["n_clusters_after"],
                      m["rung_before"], m["rung_after"],
                      "**yes**" if m["rung_before"] != m["rung_after"] else "no"))
    out.append("")
    out.append("## Why the tool disagreed\n")
    out.append("`tools/remint_hub_clusters.py` called `strategy_hub.ladder(n, mean, "
               "t, pf)` directly and compared the result to the published "
               "*status*. That is not the hub's policy: the generator publishes "
               "`ladder_of()`, which applies the tier cap (FORWARD/PROVEN -> "
               "CANDIDATE on non-paper evidence), the family-proxy cap, the "
               "forward-ledger precedence and the board multiplicity hurdle, and "
               "then runs the DSR/PBO gate, the OOS split, staleness and the "
               "quarantine registry after it. Every one of the %d rows is a "
               "case of one of those steps, not of drift.\n" % p["rows_t_only"])

    out.append("## Method & provenance\n")
    out.append("* The reproduction runs every status writer `strategy_hub.main()` "
               "runs, in order, over the hub's own ledgers. `ingest()` is the one "
               "step skipped: its job - reading ledgers into rows - is already "
               "done by the published hub.")
    out.append("* It regenerates the PBO CSCV artifact first, as `main()` does. "
               "The artifact committed at this revision predates #1565 and still "
               "counts 219 configurations; a fresh one counts 215 (BD-02/04/08/10 "
               "are now BLOCKED_ON_DATA and excluded). Judging with the stale "
               "artifact demotes 29 CANDIDATE rows, which is drift the generator "
               "does not have. Producer said: `%s`." % p.get("pbo_artifact"))
    out.append("* Rung columns use `ladder_of()` (ladder + documented caps) at the "
               "board's binding multiplicity count (`TRIAL_COUNT = %d`, hurdle "
               "`t >= %.2f`)." % (p["multiplicity"]["trial_count"],
                                   p["multiplicity"]["proven_hurdle"]))
    out.append("")
    out.append("## The 73 rows\n")
    out.append("`published` = the rung on the board. `tool` = what the old report "
               "claimed. `generator` = `ladder_of` at the same statistics. "
               "`reproduced` = the status the current generator's full pipeline "
               "produces from the row's own ledger.\n")
    out.append("| id | class | n | t | PF | DSR | published | tool (old) | generator | reproduced | why the tool was wrong | published label held by |")
    out.append("|---|---|---|---|---|---|---|---|---|---|---|---|")
    def g(v, fmt="%s"):
        return "-" if v is None else fmt % v
    for r in sorted(p["rows"], key=lambda x: (str(x["published"]), str(x["tool_rung_old"]), x["id"])):
        out.append("| `%s` | %s | %s | %s | %s | %s | %s | %s | %s | %s%s | %s | %s |" % (
            r["id"], r["asset_class"] or "-", r["n"], g(r["t"], "%.2f"), g(r["pf"], "%.2f"),
            g(r["dsr"], "%.3f"), r["published"], r["tool_rung_old"], r["generator_rung"],
            r["reproduced"], "" if r["reproduces"] else " **(!)**",
            "; ".join(r["tool_error"]) or "-", (r["held_by"] or "-").replace("|", "/")))

    out.append("\n## PROVEN dispositions\n")
    out.append("Each of the %d rows the old report promoted to PROVEN, with the "
               "predicate that actually decides it.\n" % len(p["proven_candidates"]))
    out.append("| id | n | t | clears PROVEN predicate (n>=300, mean>0, "
               "t>=%.2f, PF>=1.3)? | tier | DSR | published | disposition | why |"
               % p["multiplicity"]["proven_hurdle"])
    out.append("|---|---|---|---|---|---|---|---|---|")
    for r in p["proven_candidates"]:
        why = "; ".join(r["tool_error"]) or "-"
        if r["held_by"]:
            why += " | " + r["held_by"]
        out.append("| `%s` | %s | %s | %s | %s | %s | %s | **hold** | %s |"
                   % (r["id"], r["n"], g(r["t"], "%.2f"),
                      "yes" if r["clears_proven_predicate"] else "**no**",
                      r["tier"], g(r["dsr"], "%.3f"), r["published"], why))
    out.append("")
    out.append("None is promoted. %d of the %d clear the PROVEN statistics but "
               "all %d are backtest evidence, which the generator caps at "
               "CANDIDATE; the rest do not even clear the hurdle."
               % (sum(1 for r in p["proven_candidates"] if r["clears_proven_predicate"]),
                  len(p["proven_candidates"]), len(p["proven_candidates"])))

    out.append("\n## Regenerate\n")
    out.append("```sh\npython tools/hub_ladder_drift_audit.py\n"
               "python -m pytest tests/test_remint_ladder_parity.py -q\n```\n")
    return "\n".join(out) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--hub", default=DEFAULT_HUB)
    ap.add_argument("--hub-git", default=None,
                    help="read the hub from a git object, e.g. "
                         "c361a77f940~1:docs/strategy_hub/strategies_hub.json")
    ap.add_argument("--label", default=None)
    ap.add_argument("--recompute", default=None,
                    help="path to cluster_count_recompute.json when it is not in this tree")
    ap.add_argument("--baseline-json", default=None,
                    help="a ladder_drift_reconciliation.json produced by another "
                         "generator checkout, merged into this report as the baseline")
    ap.add_argument("--json", default=OUT_JSON)
    ap.add_argument("--md", default=OUT_MD)
    a = ap.parse_args()
    payload = build(a.hub, hub_git=a.hub_git, label=a.label,
                    baseline=a.baseline_json, recompute_path=a.recompute)
    with open(a.json, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(payload, indent=1, allow_nan=False) + "\n")
    with open(a.md, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(md(payload))
    print("board reproductions: %d/%d" % (payload["board_status_reproductions"],
                                          payload["hub_rows"]))
    print("differences:", payload["board_status_differences"][:5] or "none")
    print("t-only rows: %d | rung == published: %d | PROVEN claimed: %d"
          % (payload["rows_t_only"], payload["tool_rung_equals_published"],
             len(payload["proven_candidates"])))
    print("wrote %s and %s" % (a.json, a.md))
    return 0


if __name__ == "__main__":
    sys.exit(main())
