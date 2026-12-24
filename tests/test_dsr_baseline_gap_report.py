"""The gap between a DSR baseline and the space actually searched.

Pinned here (2026-12-24). ``audit()`` had exactly four states
(unmeasured / MISSING / UNDER / OVER) and exactly ONE baseline-vs-cells
comparison: ``mapped > effective``. That is the OVER direction only. A
baseline FAR BELOW the space that was actually searched therefore printed
``ok``, and that is the direction that matters: the baseline is the
denominator of the multiple-testing correction, so a baseline of 2 against
18 tested cells deflates the DSR as if only 2 trials had been run, and the
gate stays green.

Verified on the shipped artifacts before this change: --strict exited 0 with
every canonical class in that understated state (BOND 2 vs 18, COMMODITY 3 vs
17, CRYPTO 14 vs 894, EQUITY 19 vs 81, ETF 12 vs 48, FOREX 6 vs 37, FUTURES
3 vs 10).

This change makes the gap VISIBLE and nothing else:

  * ``audit()`` gains a ``gap`` column (effective - mapped) and a
    ``gap_state`` field (``BASELINE_BELOW_SPACE`` when the gap is positive);
  * ``gap_state`` is NOT a gating state - it is not in ``GATING_STATES``, so
    ``--strict`` exit codes are unchanged and no live verdict moves;
  * the gate keeps its teeth in the other direction: a genuine OVER (the
    baseline exceeds the tested space) and a genuine MISSING (tested cells
    but no baseline) still exit 1.

``NB_TRIALS_BY_CLASS`` is deliberately untouched: raising a baseline to close
the gap would change live verdicts and is a separate, verdict-affecting
decision.

Offline: synthetic fixtures plus the shipped registry/sidecar for the
integration checks. Nothing here writes the shipped sidecar.
"""
import json
import subprocess
import sys
from pathlib import Path

import pytest

from alpha_engine.money_ready_verdict import NB_TRIALS_BY_CLASS
from tools import dsr_trial_baseline_report as rep
from tools.dsr_trial_baseline_report import (
    GATING_STATES, audit, load_highwater, measure, record_highwater,
)

REPO = Path(__file__).resolve().parents[1]
REGISTRY = REPO / "audit_dashboard" / "data" / "pf_registry.json"
SIDECAR = REPO / "audit_dashboard" / "data" / "dsr_cell_highwater.json"
LEDGER = REPO / "audit_dashboard" / "data" / "audit3_ledger.json"

GAP_STATE = "BASELINE_BELOW_SPACE"


def _row(cls, strategy, n=1):
    return {"asset_class": cls, "strategy": strategy, "n": n}


def _by_class(rows):
    return {r["class"]: r for r in rows}


def _run_cli(*args):
    """Run the report tool as a subprocess; return (rc, stdout, stderr)."""
    proc = subprocess.run(
        [sys.executable, str(REPO / "tools" / "dsr_trial_baseline_report.py"),
         *args],
        capture_output=True, text=True, cwd=str(REPO), timeout=300,
    )
    return proc.returncode, proc.stdout, proc.stderr


# ------------------------------------------------------------- the gap report
def test_gap_is_reported_when_the_baseline_understates_the_tested_space():
    """ETF baseline 12 against 48 tested cells: the gap is visible."""
    m = measure({"by_asset_class_strategy": []},
                ledger={"cells": [_row("ETF", "s%d" % i) for i in range(48)]},
                highwater={})
    r = _by_class(audit(m))["ETF"]
    assert r["state"] == "ok"                    # gating verdict unchanged
    assert r["gap"] == 48 - NB_TRIALS_BY_CLASS["ETF"]
    assert r["gap_state"] == GAP_STATE


def test_gap_is_none_when_the_baseline_matches_the_tested_space():
    """No gap -> no informational state. A class at its exact baseline is ok."""
    n = NB_TRIALS_BY_CLASS["BOND"]
    m = measure({"by_asset_class_strategy": []},
                ledger={"cells": [_row("BOND", "s%d" % i) for i in range(n)]},
                highwater={})
    r = _by_class(audit(m))["BOND"]
    assert r["gap"] == 0
    assert r["gap_state"] is None


def test_gap_is_none_when_there_is_no_baseline():
    """A class with no baseline has no gap to report (and stays MISSING/ok)."""
    m = measure({"by_asset_class_strategy": []},
                ledger={"cells": [_row("MUTUAL_FUND", "s")]}, highwater={})
    r = _by_class(audit(m))["MUTUAL_FUND"]
    assert r["mapped"] is None
    assert r["gap"] is None
    assert r["gap_state"] is None


def test_gap_state_is_not_a_gating_state():
    """The informational state is not in the set that makes --strict exit 1."""
    assert GAP_STATE not in GATING_STATES
    assert GATING_STATES == ("MISSING", "UNDER", "OVER")


def test_shipped_artifacts_still_pass_strict_with_the_gap_present():
    """The shipped artifacts read BASELINE_BELOW_SPACE and still exit 0.

    This is the regression that matters: the gap is real on every canonical
    class, and the report must not have turned it into a gate.
    """
    rc, out, _err = _run_cli("--strict")
    assert rc == 0, out
    rows = _by_class(json.loads(_run_cli("--json")[1]))
    gapped = [r for r in rows.values() if r["gap_state"] == GAP_STATE]
    assert gapped, "expected the shipped artifacts to report a gap"
    for r in gapped:
        assert r["state"] == "ok", r
        assert r["gap"] > 0
    # The gap is visible in the human-readable table too.
    assert GAP_STATE in out


def test_shipped_artifacts_gap_matches_the_measured_space():
    """The reported gap equals effective - mapped on the shipped artifacts."""
    registry = json.loads(REGISTRY.read_text())
    ledger = json.loads(LEDGER.read_text()) if LEDGER.exists() else {}
    m = measure(registry, ledger, highwater=load_highwater(SIDECAR))
    for r in audit(m):
        if r["mapped"] is None:
            assert r["gap"] is None
            continue
        assert r["gap"] == r["effective"] - r["mapped"], r
        assert (r["gap_state"] == GAP_STATE) == (r["gap"] > 0), r


# ------------------------------------------------------- the gate keeps teeth
def test_synthetic_over_still_exits_1():
    """A baseline ABOVE the tested space is still a hard failure."""
    tmp = REPO / "audit_dashboard" / "data" / "pf_registry.json"
    assert tmp.exists()
    # EQUITY baseline 19 against a single tested cell.
    reg = REPO / "tests" / "_tmp_gap_fixture_registry.json"
    reg.write_text(json.dumps({
        "generated_utc": "2026-12-24T07:00:00Z",
        "by_asset_class_strategy": [_row("EQUITY", "only-one")],
    }))
    try:
        rc, out, _err = _run_cli("--strict", "--registry", str(reg),
                                 "--ledger", str(reg),
                                 "--highwater", str(reg))
        assert rc == 1, out
        assert "OVER" in out
    finally:
        reg.unlink()


def test_synthetic_missing_still_exits_1():
    """Tested cells but no baseline is still a hard failure (MISSING)."""
    reg = REPO / "tests" / "_tmp_gap_fixture_registry_missing.json"
    reg.write_text(json.dumps({
        "generated_utc": "2026-12-24T07:00:00Z",
        "by_asset_class_strategy": [_row("MUTUAL_FUND", "cell-%d" % i)
                                    for i in range(5)],
    }))
    try:
        rc, out, _err = _run_cli("--strict", "--registry", str(reg),
                                 "--ledger", str(reg),
                                 "--highwater", str(reg))
        assert rc == 1, out
        assert "MISSING" in out
    finally:
        reg.unlink()


def test_synthetic_over_and_missing_are_non_zero_in_the_audit_rows():
    """Same two cases at the library level: OVER and MISSING are gating."""
    over = _by_class(audit(measure(
        {"by_asset_class_strategy": [_row("EQUITY", "only-one")]},
        ledger={"cells": []}, highwater={})))
    assert over["EQUITY"]["state"] == "OVER"
    assert over["EQUITY"]["state"] in GATING_STATES

    missing = _by_class(audit(measure(
        {"by_asset_class_strategy": [_row("MUTUAL_FUND", "cell-%d" % i)
                                    for i in range(5)]},
        ledger={"cells": []}, highwater={})))
    assert missing["MUTUAL_FUND"]["state"] == "MISSING"
    assert missing["MUTUAL_FUND"]["state"] in GATING_STATES


def test_highwater_sidecar_still_protects_a_thin_book(tmp_path):
    """The high-water path is untouched: a thin book with a recorded mark is ok."""
    path = tmp_path / "hw.json"
    path.write_text(json.dumps({"schema": 1, "highwater": {"MEME": {"cells": 2}}}))
    thin = {"by_asset_class_strategy": [_row("MEME", "UNKNOWN", n=10)]}
    m = measure(thin, ledger={"cells": []}, highwater=load_highwater(path))
    r = _by_class(audit(m))["MEME"]
    assert r["state"] == "ok"
    assert r["effective"] == 2
    # MEME baseline is 2, effective 2 -> no gap.
    assert r["gap"] == 0
    assert r["gap_state"] is None
