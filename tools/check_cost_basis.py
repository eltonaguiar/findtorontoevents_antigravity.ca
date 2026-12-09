#!/usr/bin/env python3
"""No hub row may publish a statistic on a cost basis its declaration contradicts.

The check
---------
For every row in ``docs/strategy_hub/strategies_hub.json`` that carries a trade
list and a declared ``cost_bps_rt``:

1. the cost the evidence was emitted at is measured as ``gross_pct - net_pct``
   per trade (not read from the trade's ``cost_bps_rt`` stamp, which was the
   defect on seven innocent rows);
2. the declared figure must equal that measured cost within
   ``DECLARED_COST_IDENTITY_TOL_BPS`` (1 bp: two independently rounded columns
   can sit ~0.6 bps apart; a basis contradiction is a whole-bp-scale difference);
3. every published statistic (n, mean net %, t, PF, win rate) must equal its
   recomputation from the row's own published trades;
4. a row with no declared cost fails (``MissingCostError``) -- an undeclared row
   must never be read as free;
5. a row whose ledger carries no ``gross_pct`` cannot be measured: it must carry
   ``evidence.cost_basis.status == "not_restatable_from_ledger"`` with a reason.
   It is reported as unverifiable, never as verified.

Exit 1 on any violation, so CI cannot publish a number the row's own declaration
does not describe.

    python tools/check_cost_basis.py            # check, exit 1 on violation
    python tools/check_cost_basis.py --json     # machine-readable report
<<<<<<< HEAD
<<<<<<< HEAD
    python tools/check_cost_basis.py --report out.json
                                                # write the report even when it fails
    python tools/check_cost_basis.py --github   # name each blocked row in a CI annotation
=======
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
    python tools/check_cost_basis.py --report out.json
                                                # write the report even when it fails
    python tools/check_cost_basis.py --github   # name each blocked row in a CI annotation
>>>>>>> origin/main
"""
from __future__ import annotations

import argparse
import json
import os
import statistics
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from tools.cost_basis import (  # noqa: E402
    DECLARED_COST_IDENTITY_TOL_BPS, STATUS_UNRESTATABLE, basis_of, measure_applied)
from tools.cost_gate_validation import MissingCostError, resolve_row_cost  # noqa: E402

HUB = os.path.join(ROOT, "docs", "strategy_hub", "strategies_hub.json")
STAT_TOL = 0.005
T_TOL = 0.011


def _num(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def check(hub_path=HUB):
    with open(hub_path, encoding="utf-8") as fh:
        hub = json.load(fh)
    rows = hub.get("strategies") or hub.get("rows") or []
    violations, unverifiable, records = [], [], []
    for row in rows:
        rid = row.get("id") or row.get("strategy_id")
        ev = row.get("evidence") or {}
        trades = ev.get("trades") or []
        if not trades:
            continue
        try:
            declared, _prov = resolve_row_cost(row, source=os.path.basename(hub_path))
        except MissingCostError as exc:
            violations.append("%s: %s" % (rid, exc))
            continue
        applied, applied_source, complete = measure_applied(trades)
        if not complete:
            cb = ev.get("cost_basis") or {}
            if cb.get("status") != STATUS_UNRESTATABLE:
                violations.append(
                    "%s: %d trades carry no gross_pct, so the applied cost is not measurable, "
                    "and the row does not say so (cost_basis.status=%r)"
                    % (rid, len(trades), cb.get("status")))
            else:
                unverifiable.append({"id": rid, "reason": applied_source})
            continue
        if abs(declared - applied) > DECLARED_COST_IDENTITY_TOL_BPS:
            violations.append("%s: declares %g bps but its trades were emitted at %.2f bps"
                              % (rid, declared, applied))
            continue
        nets = [float(t["net_pct"]) for t in trades if _num(t.get("net_pct"))]
        if not nets:
            continue
        mean = statistics.mean(nets)
        rec = {"id": rid, "n": len(nets), "declared_bps_rt": declared,
               "measured_applied_bps": round(applied, 4),
               "published_mean": ev.get("mean_net_pct"), "recomputed_mean": round(mean, 4)}
        records.append(rec)
        if _num(ev.get("mean_net_pct")) and abs(ev["mean_net_pct"] - mean) > STAT_TOL:
            violations.append("%s: published mean %r is not the mean of its own trades (%.4f)"
                              % (rid, ev["mean_net_pct"], mean))
        if _num(ev.get("n")) and int(ev["n"]) != len(nets):
            violations.append("%s: published n %r != %d trades" % (rid, ev["n"], len(nets)))
        if _num(ev.get("t")):
            mu = mean
            sd = statistics.stdev(nets) if len(nets) > 1 else 0.0
            if sd > 0:
                # the published t may be clustered or overlap-adjusted, which is not
                # re-derivable here; only fail when the iid t is the published basis
                src = str(ev.get("t_source") or "")
                if "trade-level" in src:
                    t_iid = mu / (sd / (len(nets) ** 0.5))
                    if abs(ev["t"] - t_iid) > T_TOL:
                        violations.append("%s: published trade-level t %r != %.3f"
                                          % (rid, ev["t"], t_iid))
    return {"hub": hub_path, "rows_with_trades": sum(
        1 for r in rows if (r.get("evidence") or {}).get("trades")),
        "verified": len(records), "unverifiable": unverifiable,
<<<<<<< HEAD
<<<<<<< HEAD
        # The ids alone, so a reviewer (or a CI annotation) can compare this
        # run's blockers with the ones already red on main without parsing prose.
        "blocked_rows": [v.split(":", 1)[0].strip() for v in violations],
=======
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
        # The ids alone, so a reviewer (or a CI annotation) can compare this
        # run's blockers with the ones already red on main without parsing prose.
        "blocked_rows": [v.split(":", 1)[0].strip() for v in violations],
>>>>>>> origin/main
        "violations": violations,
        "tolerance_bps": DECLARED_COST_IDENTITY_TOL_BPS}


<<<<<<< HEAD
<<<<<<< HEAD
=======
>>>>>>> origin/main
def _github_escape(text):
    return str(text).replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")


<<<<<<< HEAD
=======
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
>>>>>>> origin/main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--hub", default=HUB)
<<<<<<< HEAD
<<<<<<< HEAD
=======
>>>>>>> origin/main
    ap.add_argument("--report", default=None, metavar="PATH",
                    help="write the machine-readable report here even when the check fails, "
                         "so a blocking run leaves the exact rows behind as an artifact")
    ap.add_argument("--github", action="store_true",
                    help="emit a GitHub Actions warning annotation per blocked row, naming it")
    a = ap.parse_args()
    rep = check(a.hub)
    if a.report:
        with open(a.report, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(rep, fh, indent=1, sort_keys=True)
            fh.write("\n")
    if a.github:
        # The step that runs this is report-only, so its annotation is the only
        # thing a reviewer sees without log access. Name the rows: "rows are off
        # their declared basis" is indistinguishable from a PR regression, while
        # "PC-01" is the same blocker main already carries.
        for v in rep["violations"]:
            rid = v.split(":", 1)[0].strip()
            print("::warning title=cost-basis blocked row %s::%s"
                  % (rid, _github_escape(v)))
        if not rep["violations"]:
            print("::notice title=cost-basis::every measured row is on its declared cost basis")
<<<<<<< HEAD
=======
    a = ap.parse_args()
    rep = check(a.hub)
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
>>>>>>> origin/main
    if a.json:
        print(json.dumps(rep, indent=1))
    else:
        print("cost basis: %d row(s) with trades | %d verified at their declared cost | "
              "%d unverifiable (no gross_pct)"
              % (rep["rows_with_trades"], rep["verified"], len(rep["unverifiable"])))
        for u in rep["unverifiable"][:8]:
            print("  unverifiable: %s (%s)" % (u["id"], u["reason"][:90]))
    if rep["violations"]:
        print("BLOCKED: %d row(s) publish a statistic on a basis their declaration contradicts"
              % len(rep["violations"]))
        for v in rep["violations"][:20]:
            print("  - " + v)
<<<<<<< HEAD
<<<<<<< HEAD
        print("blocked rows: %s" % ", ".join(rep["blocked_rows"]))
=======
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
        print("blocked rows: %s" % ", ".join(rep["blocked_rows"]))
>>>>>>> origin/main
        return 1
    print("OK: every measured row's statistics are on its declared cost basis")
    return 0


if __name__ == "__main__":
    sys.exit(main())
