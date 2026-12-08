"""Structural guard for the 2026-12-08 blanked-hub commit.

The Strategy Exploration workflow regenerates docs/strategy_hub/strategies_hub.json
on a cache-less runner. On 2026-12-08T01:22Z tools/unblock_rules.py raised
``ValueError: could not convert string to float: ''`` on the yfinance TLT panel
(the in-progress last bar downloads with a NaN close), so all four bond rules
returned no trades, submissions/buffy_unblocked.json dropped from 7 rows to 3,
and the hub's dedupe fell back to the n=0 buffy.json copies. Every anchor stamp
still matched, so ci_anchor_gate.py passed and commit 55c23c2d published a board
with BD-02/04/08/10 at BLOCKED_ON_DATA n=0 while the committed record before it
held n=105/85/143/122.

These tests pin the evidence-regression gate that now refuses that commit.
"""

import importlib.util
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("ci_anchor_gate", ROOT / "tools" / "ci_anchor_gate.py")
gate = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(gate)


def row(sid, n, status="ELIMINATED", source="buffy_unblocked.json"):
    return {
        "id": sid,
        "status": status,
        "source_file": source,
        "evidence": {"n": n, "trades": [{}] * int(n)},
    }


def hub(*rows):
    return {"strategies": list(rows)}


GOOD = hub(
    row("BD-02", 105),
    row("BD-04", 85, status="RETIRED"),
    row("BD-08", 143, status="RETIRED"),
    row("BD-10", 122),
    row("EQ-01", 40, status="CANDIDATE"),
)
BLANK = hub(
    row("BD-02", 0, status="BLOCKED_ON_DATA", source="buffy.json"),
    row("BD-04", 0, status="BLOCKED_ON_DATA", source="buffy.json"),
    row("BD-08", 0, status="BLOCKED_ON_DATA", source="buffy.json"),
    row("BD-10", 0, status="BLOCKED_ON_DATA", source="buffy.json"),
    row("EQ-01", 40, status="CANDIDATE"),
)


def test_blanking_committed_evidence_is_a_failure():
    failures, checked = gate.check_evidence_regression(BLANK, GOOD)
    assert checked == 5
    assert [f.split(":")[0] for f in failures] == ["BD-02", "BD-04", "BD-08", "BD-10"]
    assert "n 105 -> 0" in failures[0]
    assert "buffy_unblocked.json -> buffy.json" in failures[0]


def test_identical_hub_passes():
    assert gate.check_evidence_regression(GOOD, GOOD) == ([], 5)


def test_legitimate_shrink_is_not_a_blanking():
    smaller = hub(
        row("BD-02", 92),
        row("BD-04", 85, status="RETIRED"),
        row("BD-08", 143, status="RETIRED"),
        row("BD-10", 122),
        row("EQ-01", 40, status="CANDIDATE"),
    )
    assert gate.check_evidence_regression(smaller, GOOD)[0] == []


def test_row_dropped_from_the_hub_is_a_failure():
    dropped = hub(
        row("BD-02", 105),
        row("BD-04", 85, status="RETIRED"),
        row("BD-08", 143, status="RETIRED"),
        row("EQ-01", 40, status="CANDIDATE"),
    )
    failures, _ = gate.check_evidence_regression(dropped, GOOD)
    assert any(f.startswith("BD-10: row dropped") for f in failures)


def test_small_baseline_sample_is_not_examined():
    # The gated ids are present on both sides so this test isolates the
    # MIN_BASELINE_EVIDENCE_N threshold: a 5-trade baseline cannot prove a blanking.
    base = hub(row("EQ-99", 5), *[row(i, 0) for i in gate.EVIDENCE_GATE_IDS])
    cand = hub(row("EQ-99", 0, status="BLOCKED_ON_DATA"), *[row(i, 0) for i in gate.EVIDENCE_GATE_IDS])
    failures, checked = gate.check_evidence_regression(cand, base)
    assert checked == 0 and failures == []


def test_evidence_ids_absent_from_both_sides_fail():
    failures, _ = gate.check_evidence_regression(hub(), hub())
    assert len(failures) == len(gate.EVIDENCE_GATE_IDS)


def test_workflow_runs_the_gate_with_the_regression_flag():
    wf = (ROOT / ".github" / "workflows" / "strategy-exploration.yml").read_text(encoding="utf-8")
    assert wf.count("--check-evidence-regression") >= 2, (
        "the exploration gate step must run ci_anchor_gate.py --check-evidence-regression "
        "both before and after restoring the canonical hub"
    )
