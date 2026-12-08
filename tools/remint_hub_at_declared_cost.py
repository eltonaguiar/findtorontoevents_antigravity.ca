#!/usr/bin/env python3
"""Re-mint the published hub at every row's declared cost, without re-running any engine.

Why this exists
---------------
``docs/strategy_hub/strategies_hub.json`` publishes, per row, statistics that are
computed from the row's own per-trade ``net_pct`` values. Those values were
emitted by each row's engine at the engine's own cost assumption while the row
declares ``cost_bps_rt``. Until the emitter applied the declaration every time
(``tools/cost_basis.py``), a published figure could be measured at 5 bps while
the row declared 10, or at 10/0 bps on a row declaring 30.

A full ``python tools/strategy_hub.py`` re-mint fixes that, but it also re-runs
the ingest/ledger pipeline and recomputes the price-derived blocks
(``price_reproduction``, ``benchmark``, ``class_baseline_leaderboard``) from
whatever panels the machine running it has. Run outside CI that degrades real
data, so it is not a safe way to republish numbers on a workstation.

This tool re-mints only what the cost convention owns:

  * ``cost_basis_restate_row()`` (the emitter's own rule) reprices every trade at
    ``basis = max(declared cost_bps_rt, measured applied cost)`` and stamps
    ``evidence.cost_basis``;
  * n / mean / t / PF / win rate / DSR are recomputed from those trades by
    ``strategy_hub.reclassify_from_trades()``, the same call the render uses.

Everything the convention does not own is passed through byte-for-byte: the
ledgers are the published ones (no engine re-run), the price/benchmark/OOS
blocks are the published ones, and the ``status`` label is the one the pipeline's
hygiene/forward/OOS/PBO passes published - re-deriving the ladder here would
silently undo those passes. Rows whose restated DSR no longer clears the 0.95
hurdle are listed under ``remint.dsr_gate_recheck`` for the next full render
instead of being relabelled out of band.

    python tools/remint_hub_at_declared_cost.py            # re-mint, write
    python tools/remint_hub_at_declared_cost.py --dry-run  # report only
    python tools/remint_hub_at_declared_cost.py --check    # re-mint then run the
                                                           # cost-basis gate

Idempotent: a second run finds every row already at its declared cost
(``evidence.cost_basis.status == already_at_declared``) and changes nothing.
"""
from __future__ import annotations

import argparse
import copy
import datetime
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)

HUB = os.path.join(ROOT, "docs", "strategy_hub", "strategies_hub.json")
DSR_THRESHOLD = 0.95

#: Evidence fields the cost/statistics convention owns. Everything else - status,
#: status_note, status_source, benchmark, oos, price_reproduction, falsifier_* -
#: is published by other passes and is never rewritten here.
REMINT_EVIDENCE_FIELDS = (
    "trades", "cost_basis", "cost_status", "n", "mean_net_pct", "t", "t_iid",
    "t_source", "n_clusters", "design_effect", "pf", "winrate_pct",
    "wilson95_lower_winrate_pct", "wilson95_lower_claim_pct", "winrate_note",
    "winrate_claim_pct", "headline", "headline_submitted", "ledger_vs_headline",
    "ledger_vs_headline_pf", "ledger_vs_headline_winrate", "distinct_returns",
    "distinct_share", "dsr", "dsr_sr0", "dsr_trials", "dsr_convention",
    "dsr_class", "dsr_class_trials", "dsr_indeterminate", "bracket_coverage",
    "fills_unpriced", "duplicate_fills_removed", "duplicate_fills_note",
    "mean_overlap", "n_overlap", "overlap_factor", "hold_days", "t_overlap",
    "t_clustered_published",
)
REMINT_ROW_FIELDS = ("cost_bps_rt", "cost_bps_rt_corrected_from")

_REQUIRED = {"trades", "cost_basis"}


def _snapshot(row):
    ev = row.get("evidence") or {}
    return {
        "cost_bps_rt": row.get("cost_bps_rt"),
        "evidence_cost_bps_rt": ev.get("cost_bps_rt"),
        "n": ev.get("n"),
        "mean_net_pct": ev.get("mean_net_pct"),
        "t": ev.get("t"),
        "pf": ev.get("pf"),
        "dsr": ev.get("dsr"),
        "dsr_trials": ev.get("dsr_trials"),
        "status": row.get("status"),
        "trade_cost_stamps": sorted(
            {t.get("cost_bps_rt") for t in (ev.get("trades") or []) if isinstance(t, dict)},
            key=str),
    }


def remint(payload, *, expect_trials=None):
    import strategy_hub as sh  # the emitter itself: one implementation, not a copy

    rows = payload.get("strategies") or payload.get("rows") or []
    copies = copy.deepcopy(rows)
    before = {r.get("id"): _snapshot(r) for r in rows}
    # Re-mint on the copies: the emitter recomputes every statistic, the DSR at
    # its board-wide trial count, and the ladder status. The status is discarded
    # below; the numbers are merged back onto the published rows.
    sh.reclassify_from_trades(copies)
    trials = sh.TRIAL_COUNT
    if expect_trials is not None and trials != expect_trials:
        raise SystemExit("refusing to write: DSR trial count moved %r -> %r "
                         "(the published DSR ladder would be re-based)"
                         % (expect_trials, trials))

    changed, missing, recheck = [], [], []
    for row, rem in zip(rows, copies):
        rid = row.get("id")
        if ((row.get("evidence") or {}).get("trades") or []) and not (
                (rem.get("evidence") or {}).get("cost_basis")):
            missing.append(rid)
            continue
        rev, mev = row.setdefault("evidence", {}), rem.get("evidence") or {}
        if not all(k in mev for k in _REQUIRED):
            continue
        for k in REMINT_EVIDENCE_FIELDS:
            if k in mev:
                rev[k] = mev[k]
            elif k in rev:
                rev.pop(k)
        for k in REMINT_ROW_FIELDS:
            if k in rem:
                row[k] = rem[k]
            elif k in row:
                row.pop(k)
        # The declared cost is the basis the evidence was measured at; say so in
        # the evidence block too, instead of leaving the engine's old stamp there.
        if isinstance(mev.get("cost_basis"), dict):
            rev["cost_bps_rt"] = mev["cost_basis"].get("basis_bps_rt")
        after = _snapshot(row)
        delta = {k: (before[rid].get(k), after.get(k)) for k in after
                 if before[rid].get(k) != after.get(k)}
        if delta:
            changed.append({"id": rid, "delta": delta})
        if (isinstance(after.get("dsr"), (int, float)) and after["dsr"] < DSR_THRESHOLD
                and row.get("status") in ("PROVEN", "FORWARD", "CANDIDATE")):
            recheck.append({"id": rid, "status": row.get("status"), "dsr": after["dsr"],
                            "dsr_trials": after.get("dsr_trials")})
    return rows, trials, changed, missing, recheck


def main():
    ap = argparse.ArgumentParser(description="Re-mint the hub at each row's declared cost")
    ap.add_argument("--hub", default=HUB)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--check", action="store_true",
                    help="run tools/check_cost_basis.py after re-minting (and before, on --dry-run)")
    ap.add_argument("--expect-trials", type=int, default=None,
                    help="refuse to write if the DSR trial count differs from this")
    args = ap.parse_args()

    with open(args.hub, encoding="utf-8") as fh:
        payload = json.load(fh)
    rows, trials, changed, missing, recheck = remint(payload, expect_trials=args.expect_trials)

    print("re-mint at declared cost: %d row(s) with trades, DSR trials=%d, %d row(s) changed"
          % (sum(1 for r in rows if ((r.get("evidence") or {}).get("trades") or [])),
             trials, len(changed)))
    for c in changed:
        d = c["delta"]
        def fmt(key):
            old, new = d.get(key, (None, None))
            return "%s->%s" % (old, new) if key in d else "-"
        print("  %-28s cost %-14s ev_cost %-14s n %-10s mean %-18s t %-12s pf %-12s dsr %-16s"
              % (c["id"], fmt("cost_bps_rt"), fmt("evidence_cost_bps_rt"), fmt("n"),
                 fmt("mean_net_pct"), fmt("t"), fmt("pf"), fmt("dsr")))
    if missing:
        print("WARNING: %d row(s) gained trades but no cost_basis block: %s"
              % (len(missing), ", ".join(missing[:10])))
    if recheck:
        print("DSR gate recheck (status left as published, listed for the next full render):")
        for r in recheck:
            print("  %-28s status=%s restated dsr=%.4f at %s trials" %
                  (r["id"], r["status"], r["dsr"], r["dsr_trials"]))

    if args.check:
        import subprocess
        probe = args.hub
        rc = subprocess.call([sys.executable, os.path.join(ROOT, "tools", "check_cost_basis.py"),
                              "--hub", probe])
        if rc:
            return rc

    if args.dry_run:
        print("--dry-run: nothing written")
        return 0

    payload.setdefault("remint", {}).update({
        "tool": "tools/remint_hub_at_declared_cost.py",
        "at": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "basis": ("each row's declared cost_bps_rt, applied to every one of its trades "
                  "(net_pct = gross_pct - cost_bps_rt/100) before any statistic reads it; "
                  "basis = max(declared, measured applied)"),
        "scope": ("statistics + DSR re-minted from the published ledgers via "
                  "strategy_hub.reclassify_from_trades(); ledgers, price, benchmark, OOS "
                  "and status blocks passed through unchanged (no engine re-run)"),
        "dsr_trials": trials,
        "changed_rows": [c["id"] for c in changed],
        "dsr_gate_recheck": recheck,
    })
    payload["strategies"] = rows
    tmp = args.hub + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(payload, fh, indent=2, allow_nan=False)
    os.replace(tmp, args.hub)
    print("wrote %s" % args.hub)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
