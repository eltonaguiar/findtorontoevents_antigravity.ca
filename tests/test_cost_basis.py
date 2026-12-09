"""Acceptance cases for tools/cost_basis.py - one declared cost per row.

The defect: every published statistic is recomputed from per-trade ``net_pct``
values the row's engine emitted at its own cost, while the row declares
``cost_bps_rt`` on the hub. 27 rows on the 2026-12-07 board published numbers
their declaration did not describe; E1-MIMO had applied a cost to 45 of 169
trades. Nothing tied the declaration to the evidence.

These cases pin the rule (basis = max(declared, measured), applied to every
trade), the fail-loud path (a missing declaration raises instead of reading as
zero) and the disclosure path (a ledger with no gross_pct is stamped, not
silently passed).
"""
from __future__ import annotations

import copy
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from tools.cost_basis import (  # noqa: E402
    STATUS_ALREADY, STATUS_CORRECTED, STATUS_RESTATED, STATUS_UNRESTATABLE,
    audit_rows, basis_of, measure_applied, restate, restate_row)
from tools.cost_gate_validation import MissingCostError  # noqa: E402


def raises(exc, fn):
    """pytest-free `raises` so the cases also run as a plain script."""
    try:
        fn()
    except exc:
        return True
    except Exception as other:            # noqa: BLE001
        raise AssertionError("raised %s, expected %s: %s"
                             % (type(other).__name__, exc.__name__, other))
    raise AssertionError("did not raise %s" % exc.__name__)


def row(rid="R-1", cost=25, applied=8.0, n=6):
    trades = []
    for i in range(n):
        gross = 1.0 + i * 0.5
        trades.append({"symbol": "SPY", "entry_ts": "2024-01-%02d" % (i + 1),
                       "exit_ts": "2024-01-%02d" % (i + 2),
                       "gross_pct": gross, "net_pct": round(gross - applied / 100.0, 4),
                       "cost_bps_rt": applied})
    return {"id": rid, "cost_bps_rt": cost, "evidence": {"n": n, "trades": trades}}


def test_basis_is_the_higher_of_declared_and_measured():
    assert basis_of(25, 8.0) == 25
    assert basis_of(10, 20.0) == 20
    assert basis_of(10, 10.0) == 10
    # no measurement: the declaration is all we have, never a zero
    assert basis_of(7, None) == 7


def test_restatement_hits_every_trade_and_nothing_else():
    r = row(applied=8.0)
    tr, rec = restate_row(r["evidence"]["trades"], r)
    assert rec["status"] == STATUS_RESTATED and rec["basis_bps_rt"] == 25
    assert len(tr) == 6
    for t in tr:
        assert abs((t["gross_pct"] - 0.25) - t["net_pct"]) < 1e-9
        assert t["cost_bps_rt"] == 25
    # gross and every other field are untouched: no bar is re-priced
    assert [t["gross_pct"] for t in tr] == [t["gross_pct"] for t in r["evidence"]["trades"]]
    assert tr[0]["symbol"] == "SPY"


def test_partial_application_cannot_pass_as_a_basis():
    """A half-restated ledger is the E1-MIMO defect and must fail the audit."""
    r = row(applied=8.0)
    for i, t in enumerate(r["evidence"]["trades"]):
        if i % 2:
            t["net_pct"] = round(t["gross_pct"] - 0.08, 4)   # still at 8 bps
        else:
            t["net_pct"] = round(t["gross_pct"] - 0.25, 4)   # restated
    records, violations = audit_rows([r])
    assert violations, "a partially restated row passed the audit"
    assert violations[0]["max_trade_offset_bps"] > 1.0


def test_declaration_above_measurement_reprices_stricter():
    r = row(cost=30, applied=20.0)
    tr, rec = restate_row(r["evidence"]["trades"], r)
    assert rec["basis_bps_rt"] == 30 and rec["status"] == STATUS_RESTATED
    means = [t["gross_pct"] - 0.30 for t in tr]
    before = [t["gross_pct"] - 0.20 for t in r["evidence"]["trades"]]
    assert sum(means) < sum(before), "a higher declared cost must not make a row look better"


def test_measurement_above_declaration_corrects_the_declaration_not_the_evidence():
    r = row(cost=10, applied=20.0)
    tr, rec = restate_row(r["evidence"]["trades"], r)
    assert rec["status"] == STATUS_CORRECTED
    assert rec["basis_bps_rt"] == 20
    assert [t["net_pct"] for t in tr] == [t["net_pct"] for t in r["evidence"]["trades"]], (
        "lowering the evidence to the declaration would flatter the row")


def test_already_at_the_declared_cost_is_recorded_not_recharged():
    r = row(cost=20, applied=20.0)
    tr, rec = restate_row(r["evidence"]["trades"], r)
    assert rec["status"] == STATUS_ALREADY
    assert [t["net_pct"] for t in tr] == [t["net_pct"] for t in r["evidence"]["trades"]]


def test_undeclared_cost_raises_instead_of_reading_as_zero():
    """No row field, no evidence field, no per-trade stamp -> raise, never 0.

    The third level is deliberate (cost_gate_validation resolves a uniform
    per-trade stamp as a declaration), so the fixture has to remove the stamps:
    with them present the row does declare a cost, and 8 bps is honoured.
    """
    r = row()
    del r["cost_bps_rt"]
    for t in r["evidence"]["trades"]:
        t.pop("cost_bps_rt")
    assert raises(MissingCostError, lambda: restate_row(r["evidence"]["trades"], r))
    assert raises(MissingCostError, lambda: audit_rows([r]))


def test_no_gross_is_disclosed_not_silently_passed():
    r = row(cost=15, applied=10.0)
    for t in r["evidence"]["trades"]:
        t.pop("gross_pct")
    tr, rec = restate_row(r["evidence"]["trades"], r)
    assert rec["status"] == STATUS_UNRESTATABLE
    assert rec["gross_available"] is False
    assert rec["not_restatable_reason"]
    # the evidence is not invented: net_pct is exactly what the engine emitted
    assert [t["net_pct"] for t in tr] == [t["net_pct"] for t in r["evidence"]["trades"]]
    records, violations = audit_rows([r])
    assert records[0]["status"] == STATUS_UNRESTATABLE and not violations


def test_restatement_is_idempotent():
    r = row(cost=25, applied=8.0)
    tr1, rec1 = restate_row(r["evidence"]["trades"], r)
    r2 = {"id": r["id"], "cost_bps_rt": rec1["basis_bps_rt"],
          "evidence": {"trades": tr1, "cost_basis": rec1}}
    tr2, rec2 = restate_row(tr1, r2, existing=rec1)
    assert [t["net_pct"] for t in tr2] == [t["net_pct"] for t in tr1]
    assert rec2["basis_bps_rt"] == rec1["basis_bps_rt"]
    assert rec2["measured_applied_bps"] == rec1["measured_applied_bps"]


<<<<<<< HEAD
<<<<<<< HEAD
=======
>>>>>>> origin/main
def test_cli_writes_a_blocked_rows_report_and_names_the_row():
    """The CI step is report-only, so the annotation is the reviewer's only
    signal. It must name the row, and the report must survive a failing run so
    "already red on main" is distinguishable from "this PR broke it".

    Takes no argument on purpose. The ``__main__`` runner at the bottom of this
    file calls every ``test_*`` as ``fn()``, so a pytest fixture here fails the
    plain-script mode with "missing 1 required positional argument" while pytest
    mode passes - green locally, red on the CI runner (CI Tests 2026-12-08:
    "10/11 passed"). tempfile keeps both modes agreeing; see
    ``test_every_case_takes_no_arguments`` for the guard against recurrence.
    """
    import json
    import subprocess
    import sys
    import tempfile
    from pathlib import Path

    r = row("R-1", cost=30, applied=10.0)
    for t in r["evidence"]["trades"]:
        t.pop("gross_pct")                      # unmeasurable and undeclared
    with tempfile.TemporaryDirectory() as td:
        hub = Path(td) / "hub.json"
        hub.write_text(json.dumps({"strategies": [r]}), encoding="utf-8")
        rep = Path(td) / "report.json"
        out = subprocess.run(
            [sys.executable, os.path.join(ROOT, "tools", "check_cost_basis.py"),
             "--hub", str(hub), "--report", str(rep), "--github"],
            cwd=ROOT, capture_output=True, text=True)
        assert out.returncode == 1
        written = json.loads(rep.read_text(encoding="utf-8"))
        assert written["blocked_rows"] == ["R-1"]
        assert "::warning title=cost-basis blocked row R-1::" in out.stdout


def test_every_case_takes_no_arguments():
    """The __main__ runner invokes each case as fn(), so ANY case carrying a
    parameter (a pytest fixture like tmp_path, or a typo'd arg) makes script mode
    error while pytest mode passes. Bind the rule to the signatures instead of
    trusting reviewers to keep it."""
    import inspect

    offenders = sorted(
        "%s%s" % (name, inspect.signature(fn))
        for name, fn in globals().items()
        if name.startswith("test_") and callable(fn)
        and inspect.signature(fn).parameters)
    assert not offenders, (
        "cases must take no arguments (the __main__ runner calls fn()): %s"
        % offenders)


<<<<<<< HEAD
=======
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
>>>>>>> origin/main
def test_measure_applied_reads_gross_minus_net_not_the_stamp():
    """The stamp said 0 on seven innocent rows; gross - net is the measurement."""
    tr = [{"gross_pct": 1.0, "net_pct": 0.8, "cost_bps_rt": 0},
          {"gross_pct": -0.5, "net_pct": -0.7, "cost_bps_rt": 0}]
    applied, source, complete = measure_applied(tr)
    assert complete and abs(applied - 20.0) < 1e-9
    assert "gross_pct" in source


if __name__ == "__main__":
    cases = [(n, f) for n, f in sorted(globals().items()) if n.startswith("test_")]
    failed = 0
    for name, fn in cases:
        try:
            fn()
        except AssertionError as exc:
            failed += 1
            print("FAIL %-58s %s" % (name, exc))
        except Exception as exc:          # noqa: BLE001
            failed += 1
            print("ERR  %-58s %s: %s" % (name, type(exc).__name__, exc))
        else:
            print("ok   %s" % name)
    print("\n%d/%d passed" % (len(cases) - failed, len(cases)))
    raise SystemExit(1 if failed else 0)
