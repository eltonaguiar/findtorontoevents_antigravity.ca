"""The exploration publish must ship the flat ledger WITH the hub.

Measured 2026-12-09: the commit step's file list carried strategies_hub.json and the
three hub renders but none of the flat exports, so all_trades.csv/all_trades.json/
trade_log.csv froze at whichever earlier run staged them by accident (the autostash
whole-tree bug). The published CSV carried 760 legs_px cells against the hub's 835 -
one row's 75 leg-priced fills vanished - and row counts still matched, so nothing
failed. These tests pin the fix in the workflow itself, because the failure mode is a
silently shrinking file list.
"""
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github" / "workflows" / "strategy-exploration.yml"

LEDGER = ("docs/strategy_hub/all_trades.csv",
          "docs/strategy_hub/all_trades.json",
          "docs/strategy_hub/trade_log.csv")


def _steps():
    doc = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
    return {s.get("name"): s for s in doc["jobs"]["explore"]["steps"]}


def _commit_run():
    return _steps()["Commit updates"]["run"]


def test_commit_publishes_every_flat_ledger_artifact():
    run = _commit_run()
    for path in LEDGER:
        assert path in run, "commit step no longer stages %s" % path


def test_ledger_files_are_gated_on_hub_canonical():
    """A stale hub's ledger must not be published either - same condition as the hub."""
    run = _commit_run()
    assert "ledger_files=(" in run
    # the array must be populated inside the hub_canonical branch, not unconditionally
    branch = run.split('steps.gate.outputs.hub_canonical', 1)[1]
    first_else = branch.split("else", 1)[0]
    assert "ledger_files=(docs/strategy_hub/all_trades.csv" in first_else
    # and expanded into the committed file list
    assert '"${ledger_files[@]}"' in run


def test_gate_runs_the_ledger_artifact_check_before_the_commit():
    gate = _steps()["Freshness + anchor gates — refuse history rewrites and stale hubs"]["run"]
    assert "tools/check_ledger_artifacts.py" in gate
    # a failed check must restore the pair rather than publishing half of it
    assert "docs/strategy_hub/all_trades.csv" in gate
    assert "hub_canonical=false" in gate


def test_checker_exists_and_is_wired_to_the_real_paths():
    assert (ROOT / "tools" / "check_ledger_artifacts.py").is_file()
    gate = _steps()["Freshness + anchor gates — refuse history rewrites and stale hubs"]["run"]
    assert "--hub docs/strategy_hub/strategies_hub.json" in gate
    assert "--csv docs/strategy_hub/all_trades.csv" in gate
