#!/usr/bin/env python3
"""export_ledgers.py — attach the challengers' own per-trade rows to the hub submission.

`challengers.run_all()` already builds one trade dict per fill, and
`run_challenge.py` scores them, but results.json only kept the aggregates. So the
hub rows for CH-A1 .. CH-C6 shipped an n/mean/t triple with no rows behind it and
`tools/hub_grounding_check.py` classed the whole family UNGROUNDED_N — statistics
that no admissible ledger supports.

This walks the same registry over the pinned local panel snapshot and writes the
remaining `evidence.trades` rows into
`docs/strategy_hub/submissions/zooocode_bond_forex.json`. Nothing here invents a
fill: every row is the `mk_trade()` dict challengers.py produced, re-keyed to the
field names the hub's `_trade_row()` reads. The hub's own render then writes
trade_log.csv, so the durable ledger and the page cannot disagree.

    python3 research/bond_forex_challenge/export_ledgers.py          # write
    python3 research/bond_forex_challenge/export_ledgers.py --check  # verify only

Stdlib only. Idempotent: re-running reproduces the same rows from the same panel.
"""
from __future__ import annotations

import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
SUB = os.path.join(REPO, "docs", "strategy_hub", "submissions",
                   "zooocode_bond_forex.json")

if HERE not in sys.path:
    sys.path.insert(0, HERE)

import challengers  # noqa: E402
import panel as P     # noqa: E402
import stats          # noqa: E402


def hub_trade(t):
    """One challenger trade re-keyed for tools/strategy_hub.py::_trade_row().

    The hub reads entry_ts/exit_ts (not entry_date/exit_date) and derives the
    day cluster from them, so the dates are carried as ISO days. Fill prices and
    the basis travel with the row because a trade that cannot be re-priced is
    counted but not re-derivable.
    """
    return {
        "symbol": t["symbol"],
        "side": t["side"],
        "entry_ts": str(t["entry_date"]),
        "exit_ts": str(t["exit_date"]),
        "hold_days": t.get("hold_days"),
        "gross_pct": t.get("gross_pct"),
        "net_pct": t.get("net_pct"),
        "cost_bps_rt": t.get("cost_bps_rt"),
        "entry_px": t.get("entry_px"),
        "exit_px": t.get("exit_px"),
        "fill_basis": t.get("fill_basis"),
        "exit_reason": "rule-defined exit",
        "tier": "BACKTEST",
    }


def main(argv):
    check_only = "--check" in argv
    try:
        pn = P.Panel()
        res = challengers.run_all(pn)
    except FileNotFoundError as exc:
        # The panel reads a local price cache that is not committed. Say which
        # directory is missing instead of dumping a load() traceback.
        print(
            f"ERROR: price cache missing ({exc}).\n"
            "Populate data/cache/hub_scan/ with the symbols in the submission "
            "before re-exporting ledgers.",
            file=sys.stderr,
        )
        return 2

    with open(SUB) as fh:
        doc = json.load(fh)

    touched, missing, mismatched, reconciled = 0, [], [], 0
    for s in doc.get("strategies", []):
        cid = s.get("id")
        if cid not in res:
            continue
        raw = res[cid]["trades"]
        if not raw:
            missing.append(cid)
            continue
        st = stats.trade_stats(raw)
        ev = s.get("evidence") or {}
        declared_n = ev.get("n")
        declared_mean = ev.get("mean_net_pct")
        if declared_n not in (None, st["n"]):
            mismatched.append("%s: declared n=%s, regenerated n=%d"
                              % (cid, declared_n, st["n"]))
        if (isinstance(declared_mean, (int, float))
                and abs(declared_mean - st["mean_net_pct"]) > 1e-3):
            mismatched.append("%s: declared mean=%s, regenerated %s"
                              % (cid, declared_mean, st["mean_net_pct"]))
        reconciled += 1
        print("%-6s n=%-6d mean=%+8.4f t_cl=%7s clusters=%-5d pf=%s"
              % (cid, st["n"], st["mean_net_pct"], st["t_clustered"],
                 st["n_clusters"], st["pf"]))
        if check_only:
            continue
        ev["trades"] = [hub_trade(t) for t in raw]
        s["evidence"] = ev
        s["data_kind"] = "LEDGER"
        # The row used to be an aggregate-only claim; keep the old label so the
        # change of evidentiary basis stays visible on the page.
        if s.get("proof_status") != "measured_ledger":
            s["proof_status_prior"] = s.get("proof_status")
            s["proof_note_prior"] = s.get("proof_note")
        s["proof_status"] = "measured_ledger"
        s["proof_note"] = ("per-trade rows regenerated from challengers.py on the "
                           "pinned panel snapshot; the hub recomputes n/mean/"
                           "clustered t from them and exports trade_log.csv")
        touched += 1

    for m in mismatched:
        print("MISMATCH " + m, file=sys.stderr)
    for m in missing:
        print("EMPTY    %s produced no trades on this panel" % m, file=sys.stderr)

    if check_only:
        print("\ncheck only: %d row(s) reconcilable, %d mismatched, %d empty"
              % (reconciled, len(mismatched), len(missing)))
        return 2 if mismatched else 0

    with open(SUB, "w") as fh:
        json.dump(doc, fh, indent=2)
        fh.write("\n")
    print("\nattached per-trade rows to %d row(s) in %s"
          % (touched, os.path.relpath(SUB, REPO)))
    return 2 if mismatched else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
