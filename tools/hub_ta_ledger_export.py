#!/usr/bin/env python3
"""hub_ta_ledger_export.py — attach the TA/candle sweep's own per-trade rows to the hub.

`tools/ta_candle_sweep.py` already builds one trade dict per fill and writes them
into `reports/ta_sweep/results.json` under each (class, rule) cell, but the hub
rows for HEN-TAC-* shipped only the aggregate. They therefore had n>0 with no
ledger and `tools/hub_grounding_check.py` classed all 13 UNGROUNDED_N.

This copies each cell's trades into
`docs/strategy_hub/submissions/hermes-ta-candle-survivors.json` under
`evidence.trades`, re-keyed to the field names tools/strategy_hub.py::_trade_row()
reads. Nothing is computed here and nothing is invented: the rows are the sweep's
own fills, and `--check` reconciles n and mean against what the row declared.

    python3 tools/ta_candle_sweep.py --json reports/ta_sweep/results.json
    python3 tools/hub_ta_ledger_export.py --check     # verify only
    python3 tools/hub_ta_ledger_export.py             # write
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RESULTS = os.path.join(ROOT, "reports", "ta_sweep", "results.json")
SUB = os.path.join(ROOT, "docs", "strategy_hub", "submissions",
                   "hermes-ta-candle-survivors.json")

# The submission encodes the class in the row id; the sweep keys on the full name.
CLASS_OF_PREFIX = {"CRY": "CRYPTO", "EQ": "EQUITY", "ETF": "ETF"}


def hub_trade(t):
    """One sweep trade re-keyed for the hub. entry_ts/exit_ts are already ISO days."""
    return {
        "symbol": t.get("symbol"),
        "side": t.get("direction") or t.get("side"),
        "entry_ts": t.get("entry_ts"),
        "exit_ts": t.get("exit_ts"),
        "gross_pct": t.get("gross_pct"),
        "net_pct": t.get("net_pct"),
        "cost_bps_rt": t.get("cost_bps_rt"),
        "entry_px": t.get("entry_px"),
        "exit_px": t.get("exit_px"),
        "exit_reason": t.get("exit_reason") or "rule-defined exit",
        "tier": "BACKTEST",
    }


def main(argv):
    check_only = "--check" in argv
    if not Path(RESULTS).exists():
        # The sweep output is a generated artifact and is not committed. Fail
        # with the command that produces it instead of a bare FileNotFoundError.
        print(
            f"ERROR: {RESULTS} not found -- run the sweep first:\n"
            f"  python3 tools/ta_candle_sweep.py --json {RESULTS}",
            file=sys.stderr,
        )
        return 2
    with open(RESULTS) as fh:
        res = json.load(fh)
    cells = {}
    for r in res.get("results", []):
        cells[(r.get("class"), r.get("rule"))] = r

    with open(SUB) as fh:
        doc = json.load(fh)

    touched, unmatched, mismatched, drift = 0, [], [], []
    for s in doc.get("strategies", []):
        rid = str(s.get("id") or "")
        parts = rid.split("-")
        cls = CLASS_OF_PREFIX.get(parts[2]) if len(parts) > 2 else None
        rule = str(s.get("name") or "").replace("ta_candle_", "")
        # Half the submission names carry the class suffix the sweep omits
        # (_eq / _etf), so matching on the bare name left 6 rows UNMATCHED.
        cell = cells.get((cls, rule))
        if cell is None:
            for suf in ("_eq", "_etf", "_cry"):
                if rule.endswith(suf):
                    cell = cells.get((cls, rule[: -len(suf)]))
                    break
        if not cell or not cell.get("trades"):
            unmatched.append("%s (%s/%s)" % (rid, cls, rule))
            continue
        tr = cell["trades"]
        nets = [t["net_pct"] for t in tr if isinstance(t.get("net_pct"), (int, float))]
        n, mean = len(nets), (sum(nets) / len(nets) if nets else None)
        ev = s.get("evidence") or {}
        dm = ev.get("mean_net_pct")
        # The declared aggregate came from an earlier panel snapshot; today's
        # panel is longer, so n drifts. That is a finding, not a failure: the
        # hub records it in ledger_vs_headline and the page shows both. Only a
        # sign flip or an unusable cell is structural enough to block.
        if ev.get("n") not in (None, n):
            drift.append("%s: declared n=%s, regenerated n=%d"
                         % (rid, ev.get("n"), n))
        if isinstance(dm, (int, float)) and mean is not None:
            if abs(dm - mean) > 5e-3 and (dm >= 0) != (mean >= 0):
                mismatched.append("%s: declared mean=%s, regenerated %.4f (sign flip)"
                                  % (rid, dm, mean))
            elif abs(dm - mean) > 5e-3:
                drift.append("%s: declared mean=%s, regenerated %.4f"
                             % (rid, dm, mean))
        print("%-22s %-8s %-22s n=%-5d mean=%+.4f" % (rid, cls, rule, n, mean or 0))
        if check_only:
            continue
        ev["trades"] = [hub_trade(t) for t in tr]
        s["evidence"] = ev
        s["data_kind"] = "LEDGER"
        if s.get("proof_status") != "measured_ledger":
            s["proof_status_prior"] = s.get("proof_status")
            s["proof_note_prior"] = s.get("proof_note")
        s["proof_status"] = "measured_ledger"
        s["proof_note"] = ("per-trade rows regenerated by tools/ta_candle_sweep.py "
                           "on the local daily panel; the hub recomputes n/mean/"
                           "clustered t from them and exports trade_log.csv")
        touched += 1

    for m in unmatched:
        print("UNMATCHED %s" % m, file=sys.stderr)
    for m in drift:
        print("DRIFT     %s" % m, file=sys.stderr)
    for m in mismatched:
        print("MISMATCH  %s" % m, file=sys.stderr)
    if check_only:
        total = len(doc.get("strategies", []))
        print("\ncheck only: %d of %d row(s) matched, %d unmatched, %d drift, "
              "%d structural mismatch"
              % (total - len(unmatched), total, len(unmatched), len(drift),
                 len(mismatched)))
        return 2 if mismatched or unmatched else 0
    with open(SUB, "w") as fh:
        json.dump(doc, fh, indent=2)
        fh.write("\n")
    print("\nattached per-trade rows to %d row(s) in %s"
          % (touched, os.path.relpath(SUB, ROOT)))
    return 2 if mismatched else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
