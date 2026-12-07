"""The cost gate must reject an un-priced row instead of repricing it at zero.

Regression contract for the "cost gate is a no-op" defect: a row whose
``cost_bps_rt`` is null/absent/non-numeric used to be repriced at an assumed cost
of zero, so it could not fail a 2x-cost stress test. These tests pin:

  * the validation raises a named error (file, strategy id, field) for null,
    absent, non-numeric, boolean, negative and non-finite costs;
  * a numeric cost passes and reports where it came from;
  * no module on the gate path contains a zero-default for the cost field;
  * the gate function (pick_rigor_gates.gates_for) and the CLI both fail closed.
"""
from __future__ import annotations

import csv
import json
import os
import pathlib
import re
import sys

import pytest

REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tools import cost_gate_validation as cv          # noqa: E402
from tools import pick_rigor_gates as prg             # noqa: E402

SOURCE = "strategies_hub.json"


def _row(**kw):
    row = {"id": "FU_MULTI_TREND", "asset_class": "FUTURES", "status": "CANDIDATE",
           "evidence": {}}
    row.update(kw)
    return row


# --- rejection paths -------------------------------------------------------

def test_null_row_cost_raises_with_the_spec_message():
    row = _row(cost_bps_rt=None)
    with pytest.raises(cv.MissingCostError) as ei:
        cv.resolve_row_cost(row, source=SOURCE)
    assert str(ei.value) == (
        "strategies_hub.json: FU_MULTI_TREND has null cost_bps_rt; "
        "explicit class-appropriate cost is required")
    assert ei.value.row_id == "FU_MULTI_TREND"
    assert ei.value.field == "cost_bps_rt"
    assert ei.value.reason == "null"


def test_absent_row_cost_raises_as_missing():
    with pytest.raises(cv.MissingCostError) as ei:
        cv.resolve_row_cost(_row(), source=SOURCE)
    assert ei.value.reason == "absent"
    assert "is missing cost_bps_rt" in str(ei.value)
    assert "FU_MULTI_TREND" in str(ei.value)


def test_string_cost_is_rejected_as_non_numeric():
    """A JSON numeric field holding "20" is a contract violation, not a cost."""
    with pytest.raises(cv.MissingCostError) as ei:
        cv.resolve_row_cost(_row(cost_bps_rt="20"), source=SOURCE)
    assert ei.value.reason == "non-numeric"
    assert "'20'" in str(ei.value)


def test_boolean_cost_is_rejected():
    with pytest.raises(cv.MissingCostError) as ei:
        cv.resolve_row_cost(_row(cost_bps_rt=True), source=SOURCE)
    assert ei.value.reason == "non-numeric"


def test_negative_cost_is_rejected():
    with pytest.raises(cv.MissingCostError) as ei:
        cv.resolve_row_cost(_row(cost_bps_rt=-8), source=SOURCE)
    assert ei.value.reason == "negative"


def test_nan_cost_is_rejected():
    with pytest.raises(cv.MissingCostError) as ei:
        cv.resolve_row_cost(_row(cost_bps_rt=float("nan")), source=SOURCE)
    assert ei.value.reason == "non-finite"


def test_non_numeric_evidence_cost_is_rejected_when_row_field_absent():
    with pytest.raises(cv.MissingCostError) as ei:
        cv.resolve_row_cost(_row(evidence={"cost_bps_rt": "cheap"}), source=SOURCE)
    assert ei.value.reason == "non-numeric"


# --- accepted paths --------------------------------------------------------

def test_numeric_row_cost_passes_and_reports_provenance():
    cost, provenance = cv.resolve_row_cost(_row(cost_bps_rt=8), source=SOURCE)
    assert cost == pytest.approx(8.0)
    assert provenance == "row.cost_bps_rt"


def test_float_row_cost_passes():
    assert cv.resolve_row_cost(_row(cost_bps_rt=20.0))[0] == pytest.approx(20.0)


def test_evidence_cost_used_when_row_field_absent():
    cost, provenance = cv.resolve_row_cost(_row(evidence={"cost_bps_rt": 12}))
    assert cost == pytest.approx(12.0)
    assert provenance == "evidence.cost_bps_rt"


def test_null_row_field_is_not_shadowed_by_a_numeric_evidence_cost():
    """A declared-null row field is skipped, never read as zero, and the explicit
    evidence declaration is what the gate uses."""
    row = _row(cost_bps_rt=None, evidence={"cost_bps_rt": 20})
    cost, provenance = cv.resolve_row_cost(row)
    assert cost == pytest.approx(20.0)
    assert provenance == "evidence.cost_bps_rt"


def test_per_trade_costs_used_when_no_row_or_evidence_cost():
    row = _row(evidence={"trades": [{"cost_bps_rt": 20}, {"cost_bps_rt": "20"}]})
    cost, provenance = cv.resolve_row_cost(row)
    assert cost == pytest.approx(20.0)
    assert provenance.startswith("per-trade cost_bps_rt")


def test_one_unpriced_trade_still_rejects_the_row():
    row = _row(evidence={"trades": [{"cost_bps_rt": 20}, {"cost_bps_rt": None}]})
    with pytest.raises(cv.MissingCostError) as ei:
        cv.resolve_row_cost(row)
    assert ei.value.reason == "null"


# --- per-trade repricing ---------------------------------------------------

def test_cost_for_trade_prefers_the_trade_stamp():
    assert cv.cost_for_trade({"cost_bps_rt": "12"}, 0, row_cost=8.0) == pytest.approx(12.0)


def test_cost_for_trade_falls_back_to_the_row_cost_not_zero():
    assert cv.cost_for_trade({"cost_bps_rt": ""}, 3, row_cost=8.0) == pytest.approx(8.0)


def test_cost_for_trade_raises_when_nothing_is_declared():
    with pytest.raises(cv.MissingCostError) as ei:
        cv.cost_for_trade({"cost_bps_rt": None}, 3, row_cost=None,
                          row_id="FU_MULTI_TREND", source=SOURCE)
    assert "FU_MULTI_TREND" in str(ei.value)


# --- the gate itself -------------------------------------------------------

def _trades(n=6, cost="20", net="0.50"):
    return [{"trade_id": "T%d" % i, "symbol": "ES=F", "net_pct": net,
             "gross_pct": "0.58", "cost_bps_rt": cost,
             "entry_utc": "2024-0%d-01T14:30:00Z" % (i % 9 + 1),
             "exit_utc": "2024-0%d-15T14:30:00Z" % (i % 9 + 1)}
            for i in range(n)]


def test_gates_for_raises_on_a_null_cost_row():
    row = _row(cost_bps_rt=None)
    with pytest.raises(cv.MissingCostError) as ei:
        prg.gates_for(("hermes", "FU_MULTI_TREND"), row, _trades(), 1)
    assert "FU_MULTI_TREND" in str(ei.value)
    assert "null cost_bps_rt" in str(ei.value)


def test_gates_for_accepts_a_numeric_cost_and_keeps_the_stress_computable():
    row = _row(cost_bps_rt=8, evidence={"n": 6, "mean_net_pct": 0.5})
    g = prg.gates_for(("hermes", "FU_MULTI_TREND"), row, _trades(), 1)
    assert g["COST_DECLARED"]["pass"] is True
    assert "8.00 bps" in g["COST_DECLARED"]["detail"]
    assert g["COST_STRESS_2X"]["pass"] is not None   # computable, not N/A


def test_cost_stress_actually_charges_the_double_cost():
    """Positive control: 0.50% net on 20 bps costs 0.20% at 2x, leaving 0.30%."""
    row = _row(cost_bps_rt=20, evidence={"n": 6, "mean_net_pct": 0.5})
    g = prg.gates_for(("hermes", "X"), row, _trades(net="0.20", cost="20"), 1)
    # 0.20 - 1.0*20/100 = 0.00 -> exactly breakeven is not a pass
    assert g["COST_STRESS_2X"]["pass"] is False


def test_no_zero_coercion_remains_on_the_gate_path():
    """Static guard: the gate modules must not contain a zero default for cost."""
    bad = []
    for name in ("pick_rigor_gates.py", "hub_exposure_null.py",
                 "cost_gate_validation.py"):
        text = (REPO_ROOT / "tools" / name).read_text(encoding="utf-8")
        for pat in (r"cost_bps_rt\"\)\s*or\s*0", r"cost_bps_rt\",\s*0\)",
                    r"cost_bps_rt'\)\s*or\s*0", r"cost_bps_rt',\s*0\)"):
            if re.search(pat, text):
                bad.append("%s matches %s" % (name, pat))
    assert bad == []


# --- CLI fails closed ------------------------------------------------------

def _write_fixture(tmp_path, hub_rows):
    hub = tmp_path / "strategies_hub.json"
    hub.write_text(json.dumps({"protocol": "test", "strategies": hub_rows}),
                   encoding="utf-8")
    ledger = tmp_path / "trade_log.csv"
    with open(ledger, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["agent", "row_id", "trade_id", "symbol", "net_pct", "gross_pct",
                    "cost_bps_rt", "entry_utc", "exit_utc"])
        for r in hub_rows:
            for i, t in enumerate(r["evidence"].get("trades") or []):
                w.writerow([r["agent"], r["id"], "T%d" % i, t.get("symbol", "ES=F"),
                            t.get("net_pct"), t.get("gross_pct"),
                            t.get("cost_bps_rt"), t.get("entry_utc"),
                            t.get("exit_utc")])
    return str(hub), str(ledger)


def test_cli_reports_and_exits_nonzero_when_a_cost_is_null(tmp_path, monkeypatch, capsys):
    good = {"id": "OK_ROW", "agent": "hermes", "asset_class": "EQUITY",
            "status": "CANDIDATE", "cost_bps_rt": 10,
            "evidence": {"n": 1, "mean_net_pct": 0.5, "trades": _trades(1, "10")}}
    bad = {"id": "FU_MULTI_TREND", "agent": "hermes", "asset_class": "FUTURES",
           "status": "CANDIDATE", "cost_bps_rt": None,
           "evidence": {"n": 1, "mean_net_pct": 0.5, "trades": _trades(1, None)}}
    hub, ledger = _write_fixture(tmp_path, [good, bad])
    monkeypatch.setattr(prg, "PAYLOAD", hub)
    monkeypatch.setattr(prg, "LEDGER", ledger)
    rc = prg.main(["--check"])
    out = capsys.readouterr().out
    assert rc == 2
    assert "strategies_hub.json: FU_MULTI_TREND has null cost_bps_rt" in out
    assert "COST_UNDECLARED" in out
