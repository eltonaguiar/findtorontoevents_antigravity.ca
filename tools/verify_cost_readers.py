#!/usr/bin/env python3
"""Audit every out-of-gate cost reader against the real hub, and prove none defaults to 0.

The cost gate rejects an undeclared ``cost_bps_rt`` (tools/cost_gate_validation.py).
Five other readers used to coerce the same field to zero, so an unpriced row could
be marked, reconciled or rendered as a free strategy outside the gate. This tool
re-runs each reader's real input and asserts the property that replaced the
default: an undeclared cost is *excluded and visible*, never a number.

Checks (each prints expected vs actual):
  no_zero_defaults        no reader module still contains a literal 0 default
  hub_census              hub rows with no usable cost are rejected by the resolver
  forward_tracker         submissions/hermes.json rows + marks in forward_state.json
  forward_progress        prereg_forward.json tests + the generated page
  row_reconcile           every trade_log.csv row, stamped like the reader stamps it
  theory_lab_book         theory_lab/paper_tracker/book.json legs
  theory_lab_submission   docs/strategy_hub/submissions/cursor-composer-theorylab.json
  undeclared_artifacts    no record stamped COST_UNDECLARED carries a cost-derived number
  hub_nulls_never_zero    the hub's null-cost rows, none of them shown as 0.0 anywhere

Run:
  python3 tools/verify_cost_readers.py             # report
  python3 tools/verify_cost_readers.py --check     # exit 1 on any failed check
  python3 tools/verify_cost_readers.py --self-test # negative controls: every check must
                                                   # fail on a deliberately broken fixture
"""
from __future__ import annotations

import argparse
import collections
import csv
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from tools import cost_readers as cr                       # noqa: E402
from tools import forward_tracker as ft                    # noqa: E402
from tools import hub_forward_progress as fp               # noqa: E402
from tools import hub_row_reconcile as rr                  # noqa: E402
from tools.cost_gate_validation import MissingCostError    # noqa: E402

HUB_JSON = os.path.join(ROOT, "docs", "strategy_hub", "strategies_hub.json")
HERMES = os.path.join(ROOT, "docs", "strategy_hub", "submissions", "hermes.json")
STATE = os.path.join(ROOT, "research", "hermes_edge_lab", "forward_state.json")
PAGE = os.path.join(ROOT, "docs", "strategy_hub", "forward_progress.html")
FWD_OUT = os.path.join(ROOT, "docs", "strategy_hub", "forward_progress.json")
BOOK = os.path.join(ROOT, "theory_lab", "paper_tracker", "book.json")
PERF = os.path.join(ROOT, "theory_lab", "paper_tracker", "performance.json")
SUB = os.path.join(ROOT, "docs", "strategy_hub", "submissions", "cursor-composer-theorylab.json")

READER_MODULES = [
    os.path.join(ROOT, "tools", "forward_tracker.py"),
    os.path.join(ROOT, "tools", "hub_forward_progress.py"),
    os.path.join(ROOT, "tools", "hub_row_reconcile.py"),
    os.path.join(ROOT, "tools", "theory_lab_paper_mark.py"),
    os.path.join(ROOT, "tools", "theory_lab_sync_hub_submission.py"),
]
# Fields that only exist because a cost was declared. A record stamped
# COST_UNDECLARED must not carry a number in any of them.
COST_DERIVED = ("cost_bps_rt", "unrealized_pct_net", "net_pct", "net_pnl", "cost")


def load(path):
    with open(path) as fh:
        return json.load(fh)


def is_num(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def walk(node):
    """Yield every dict inside a JSON document (dicts and lists, any depth)."""
    if isinstance(node, dict):
        yield node
        for v in node.values():
            yield from walk(v)
    elif isinstance(node, list):
        for v in node:
            yield from walk(v)


def has_any_numeric_cost(row):
    """True when the row declares a numeric cost at any level the resolver accepts."""
    levels = [row.get("cost_bps_rt"), (row.get("evidence") or {}).get("cost_bps_rt")]
    for trade in (row.get("evidence") or {}).get("trades") or []:
        levels.append((trade or {}).get("cost_bps_rt"))
    for v in levels:
        if is_num(v):
            return True
        if isinstance(v, str) and v.strip():
            try:
                float(v)
                return True
            except ValueError:
                pass
    return False


# --- checks ----------------------------------------------------------------

def check_no_zero_defaults(paths=None):
    paths = READER_MODULES if paths is None else paths
    bad = {}
    for path in paths:
        hits = cr.zero_coercion_sites(open(path, encoding="utf-8").read())
        if hits:
            bad[os.path.basename(path)] = hits
    return (not bad, "%d reader module(s)" % len(paths),
            "zero defaults on cost_bps_rt: %s" % bad if bad else "0 zero defaults", bad)


def check_hub_census(rows):
    undeclared = [r for r in rows if not has_any_numeric_cost(r)]
    resolvable = []
    for r in undeclared:
        try:
            ft.row_cost_bps(r, source="strategies_hub.json")
            resolvable.append(r["id"])
        except MissingCostError:
            pass
    return (not resolvable,
            "%d hub rows; %d declare no numeric cost at any level" % (len(rows), len(undeclared)),
            "%d of those still resolved to a number (%s)" % (len(resolvable), resolvable[:5]),
            {"rows": len(rows), "undeclared": [r["id"] for r in undeclared],
             "leaked": resolvable})


def check_forward_tracker(rows, state_path=None):
    state_path = STATE if state_path is None else state_path
    bad = []
    for r in rows:
        try:
            ft.row_cost_bps(r, source=ft.HERMES_NAME)
        except MissingCostError as exc:
            bad.append(str(exc))
    n_open, state_bad = 0, []
    if os.path.exists(state_path):
        for b in (load(state_path).get("state") or {}).values():
            for p in b.get("open_positions") or []:
                n_open += 1
                if p.get("cost_status") == cr.COST_UNDECLARED and p.get("unrealized_pct_net") is not None:
                    state_bad.append(p.get("symbol"))
    return (not bad and not state_bad,
            "%d row(s), %d open position(s)" % (len(rows), n_open),
            "%d row(s) without a declared cost; %d undeclared mark(s) carrying a number"
            % (len(bad), len(state_bad)),
            {"row_errors": bad, "state_errors": state_bad})


def check_forward_progress(doc=None, page_path=None):
    doc = fp.build(fp.today()) if doc is None else doc
    page_path = PAGE if page_path is None else page_path
    missing_marker = [t["id"] for t in doc["tests"]
                      if t.get("cost_bps_rt") is None
                      and t.get("cost_status") != cr.COST_UNDECLARED]
    page_bad = []
    undeclared_ids = {t["id"] for t in doc["tests"]
                      if t.get("cost_status") == cr.COST_UNDECLARED}
    if os.path.exists(page_path):
        page = open(page_path, encoding="utf-8", errors="replace").read()
        for tid in undeclared_ids:
            for seg in page.split("<div class='testcard'>"):
                if seg.startswith("<b>%s</b>" % tid) and "cost 0.0 bps" in seg:
                    page_bad.append(tid)
    return (not missing_marker and not page_bad,
            "%d pre-registered test(s), %d undeclared" % (len(doc["tests"]), len(undeclared_ids)),
            "%d null cost(s) missing the marker; %d rendered as 0.0 bps"
            % (len(missing_marker), len(page_bad)),
            {"without_marker": missing_marker, "rendered_zero": page_bad,
             "undeclared": sorted(undeclared_ids)})


def check_row_reconcile(path=None, stamp=None):
    path = rr.TRADE_LOG if path is None else path
    stamp = rr.stamp_declared_costs if stamp is None else stamp
    groups = collections.OrderedDict()
    with open(path, newline="") as fh:
        for r in csv.DictReader(fh):
            key = (r.get("row") or r.get("row_id") or "").strip()
            groups.setdefault(key, []).append(rr.parse_trade_row(r))
    undeclared_rows, undeclared_trades, leaked = 0, 0, 0
    for key, trades in groups.items():
        stamp(trades, key)
        if any(t.get("cost_status") == cr.COST_UNDECLARED for t in trades):
            undeclared_rows += 1
            undeclared_trades += len(trades)
            leaked += sum(1 for t in trades if is_num(t.get("cost_bps_rt")) and t["cost_bps_rt"] == 0.0)
    return (leaked == 0,
            "%d row(s), %d trades" % (len(groups), sum(map(len, groups.values()))),
            "%d undeclared row(s) (%d trades) -> %d coerced to 0.0"
            % (undeclared_rows, undeclared_trades, leaked),
            {"undeclared_rows": undeclared_rows, "undeclared_trades": undeclared_trades,
             "zero_leaks": leaked})


def check_theory_book(path=None):
    path = BOOK if path is None else path
    if not os.path.exists(path):
        return (True, "book absent", "skipped (no book file)", {})
    legs = load(path).get("legs") or []
    bad = []
    for leg in legs:
        try:
            cr.resolve_cost(leg, source="book.json", row_id=leg.get("theory_id"))
        except MissingCostError as exc:
            if leg.get("cost_status") != cr.COST_UNDECLARED:
                bad.append(str(exc))
    return (not bad, "%d book leg(s)" % len(legs),
            "%d leg(s) unresolved without the COST_UNDECLARED marker" % len(bad), {"errors": bad})


def check_theory_submission(path=None):
    path = SUB if path is None else path
    if not os.path.exists(path):
        return (True, "submission absent", "skipped (no submission file)", {})
    doc = load(path)
    trades, null_cost = 0, 0
    for s in doc.get("strategies") or []:
        for t in (s.get("evidence") or {}).get("trades") or []:
            trades += 1
            if not is_num(t.get("cost_bps_rt")):
                null_cost += 1
    return (null_cost == 0, "%d appended trade(s)" % trades,
            "%d appended trade(s) without a numeric cost" % null_cost,
            {"trades": trades, "null_cost": null_cost})


def check_undeclared_artifacts(paths=None):
    """No record stamped COST_UNDECLARED may carry a cost-derived number."""
    paths = (BOOK, PERF, SUB, FWD_OUT, HERMES, STATE) if paths is None else paths
    bad, scanned = [], 0
    for path in paths:
        if not os.path.exists(path):
            continue
        try:
            doc = load(path)
        except ValueError:
            continue
        for rec in walk(doc):
            if rec.get("cost_status") != cr.COST_UNDECLARED:
                continue
            scanned += 1
            for field in COST_DERIVED:
                if is_num(rec.get(field)):
                    bad.append("%s: %s=%r" % (os.path.basename(path), field, rec[field]))
    return (not bad, "%d generated artifact(s) scanned" % sum(os.path.exists(p) for p in paths),
            "%d COST_UNDECLARED record(s), %d carrying a number" % (scanned, len(bad)),
            {"records": scanned, "errors": bad})


def check_hub_nulls_never_zero(rows, trade_log=None):
    """The card's acceptance: the hub's null-cost rows must never surface as 0.0."""
    trade_log = rr.TRADE_LOG if trade_log is None else trade_log
    null_rows = {r["id"]: r for r in rows if not has_any_numeric_cost(r)}
    csv_costs = {}
    with open(trade_log, newline="") as fh:
        for r in csv.DictReader(fh):
            key = (r.get("row") or r.get("row_id") or "").strip()
            csv_costs.setdefault(key, []).append((r.get("cost_bps_rt") or "").strip())

    def norm(s):
        return "".join(ch for ch in str(s).lower() if ch.isalnum())

    by_norm = {norm(k): k for k in csv_costs}
    seen, zero = [], []
    for rid in null_rows:
        key = by_norm.get(norm(rid))
        if key is None:
            continue
        seen.append(rid)
        cells = [c for c in csv_costs[key] if c]
        if cells and all(float(c) == 0.0 for c in cells):
            zero.append(rid)
    return (not zero,
            "%d hub row(s) with no numeric cost" % len(null_rows),
            "%d of them appear in trade_log.csv; %d shown as 0.0 cost" % (len(seen), len(zero)),
            {"hub_rows_without_cost": len(null_rows), "seen_in_trade_log": seen,
             "rendered_zero": zero})


# --- runner ----------------------------------------------------------------

def run_all(hub_rows=None, hermes_rows=None):
    if hub_rows is None:
        hub_rows = load(HUB_JSON)["strategies"]
    if hermes_rows is None:
        hermes_rows = load(HERMES)["strategies"]
    checks = collections.OrderedDict()
    checks["no_zero_defaults"] = check_no_zero_defaults()
    checks["hub_census"] = check_hub_census(hub_rows)
    checks["forward_tracker"] = check_forward_tracker(hermes_rows)
    checks["forward_progress"] = check_forward_progress()
    checks["row_reconcile"] = check_row_reconcile()
    checks["theory_lab_book"] = check_theory_book()
    checks["theory_lab_submission"] = check_theory_submission()
    checks["undeclared_artifacts"] = check_undeclared_artifacts()
    checks["hub_nulls_never_zero"] = check_hub_nulls_never_zero(hub_rows)
    return checks


def _null_hub_row():
    return {"id": "FU_MULTI_TREND", "asset_class": "FUTURES",
            "cost_bps_rt": None, "evidence": {"cost_bps_rt": None, "trades": []}}


def self_test():
    """Negative controls: every check must FAIL on a fixture that reproduces the bug.

    A check that cannot fail is not evidence, so each one is run once against the
    real data (must pass) and once against a deliberately broken fixture (must fail).
    """
    controls = []

    def control(name, broken):
        controls.append((name, broken))

    with tempfile.TemporaryDirectory() as td:
        # 1. a reader with the old zero default
        bad_mod = os.path.join(td, "bad_reader.py")
        open(bad_mod, "w").write('cost = row["evidence"].get("cost_bps_rt", 0)\n')
        control("no_zero_defaults", check_no_zero_defaults([bad_mod])[0] is False)

        # 2. a resolver that hands back 0.0 for an undeclared row
        saved = ft.row_cost_bps
        ft.row_cost_bps = lambda row, source=None: (0.0, "fake")
        try:
            control("hub_census", check_hub_census([_null_hub_row()])[0] is False)
        finally:
            ft.row_cost_bps = saved

        # 3. a submission row with no declared cost
        control("forward_tracker",
                check_forward_tracker([_null_hub_row()], state_path=os.path.join(td, "none.json"))[0] is False)

        # 4. a page that printed 0.0 bps for an undeclared test
        page = os.path.join(td, "p.html")
        open(page, "w").write("<div class='testcard'><b>KYT-01</b> &middot; cost 0.0 bps</div>")
        doc = {"tests": [{"id": "KYT-01", "cost_bps_rt": None}]}
        control("forward_progress", check_forward_progress(doc=doc, page_path=page)[0] is False)

        # 5. a CSV with blank costs and a stamper that still writes 0.0
        csv_path = os.path.join(td, "trade_log.csv")
        with open(csv_path, "w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=["row", "row_id", "symbol", "side", "entry_utc",
                                               "exit_utc", "hold_days", "exit_reason",
                                               "cost_bps_rt", "net_pct", "tier"])
            w.writeheader()
            w.writerow({"row": "FU-06", "row_id": "FU-06", "symbol": "ES=F", "side": "LONG",
                        "entry_utc": "2026-01-01", "exit_utc": "2026-01-02", "hold_days": "1",
                        "exit_reason": "TIME", "cost_bps_rt": "", "net_pct": "1.0",
                        "tier": "BACKTEST"})

        def zero_stamper(trades, row_id):
            for t in trades:
                t["cost_bps_rt"] = 0.0
                t["cost_status"] = cr.COST_UNDECLARED
            return trades

        control("row_reconcile", check_row_reconcile(path=csv_path, stamp=zero_stamper)[0] is False)

        # 6. a book leg with no cost and no marker
        book = os.path.join(td, "book.json")
        json.dump({"legs": [{"theory_id": "T-1", "status": "OPEN"}]}, open(book, "w"))
        control("theory_lab_book", check_theory_book(path=book)[0] is False)

        # 7. a submission with an appended trade that has no cost
        sub = os.path.join(td, "sub.json")
        json.dump({"strategies": [{"id": "T-1", "evidence": {"trades": [{"cost_bps_rt": None}]}}]},
                  open(sub, "w"))
        control("theory_lab_submission", check_theory_submission(path=sub)[0] is False)

        # 8. an artifact that stamps COST_UNDECLARED and still carries a net number
        art = os.path.join(td, "art.json")
        json.dump({"legs": [{"cost_status": cr.COST_UNDECLARED, "net_pct": 0.0}]}, open(art, "w"))
        control("undeclared_artifacts", check_undeclared_artifacts([art])[0] is False)

        # 9. a hub null-cost row whose CSV ledger says 0.0
        with open(csv_path, "w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=["row", "row_id", "cost_bps_rt"])
            w.writeheader()
            w.writerow({"row": "Fu Multi Trend", "row_id": "FU_MULTI_TREND", "cost_bps_rt": "0.0"})
        control("hub_nulls_never_zero",
                check_hub_nulls_never_zero([_null_hub_row()], trade_log=csv_path)[0] is False)

    print("negative controls (each check must fail on the broken fixture):")
    failed = [n for n, ok in controls if not ok]
    for name, ok in controls:
        print("  [%s] %s" % ("bites" if ok else "MISSED", name))
    print("\n%d control(s), %d did not bite" % (len(controls), len(failed)))
    return 1 if failed else 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="exit 1 if any check fails")
    ap.add_argument("--json", action="store_true", help="emit machine-readable results")
    ap.add_argument("--self-test", action="store_true", help="run the negative controls")
    a = ap.parse_args()

    if a.self_test:
        return self_test()

    checks = run_all()
    failed = [k for k, v in checks.items() if not v[0]]
    if a.json:
        print(json.dumps({k: {"ok": v[0], "expected": v[1], "actual": v[2], "detail": v[3]}
                          for k, v in checks.items()}, indent=1))
    else:
        for name, (ok, expected, actual, _detail) in checks.items():
            print("[%s] %-22s expected %s | actual %s"
                  % ("ok" if ok else "FAIL", name, expected, actual))
        print("\n%d check(s), %d failed%s"
              % (len(checks), len(failed), (": " + ", ".join(failed)) if failed else ""))
        print("cost readers: %s" % ("OK" if not failed else "FAILED"))
    return 1 if (a.check and failed) else 0


if __name__ == "__main__":
    raise SystemExit(main())
