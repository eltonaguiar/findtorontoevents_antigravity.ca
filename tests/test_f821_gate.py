"""Tests for the F821 triage gate (tools/f821_gate.py).

The gate is what catches the class of defect behind issue #1551: a name that is
referenced but never bound, hidden inside `except Exception: continue` so no
runtime path ever reports it.  These tests pin the three decisions the gate
makes -- how findings are grouped, what counts as "new", and what happens when
the baseline is missing -- without invoking ruff.
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
GATE_PATH = REPO_ROOT / "tools" / "f821_gate.py"

spec = importlib.util.spec_from_file_location("f821_gate", GATE_PATH)
gate = importlib.util.module_from_spec(spec)
sys.modules.setdefault("f821_gate", gate)
spec.loader.exec_module(gate)


def finding(path: str, message: str, row: int = 1) -> dict:
    return {"filename": path, "message": message, "location": {"row": row}}


def test_classify_groups_by_file_and_symbol_not_by_line(tmp_path):
    root = tmp_path
    findings = [
        finding(str(root / "a.py"), "Undefined name `pd`", 10),
        finding(str(root / "a.py"), "Undefined name `pd`", 42),
        finding(str(root / "b.py"), "Undefined name `logger`", 7),
    ]
    assert gate.classify(findings, str(root)) == {"a.py::pd": 2, "b.py::logger": 1}


def test_classify_survives_an_unrecognised_message(tmp_path):
    out = gate.classify([finding(str(tmp_path / "c.py"), "something else entirely")], str(tmp_path))
    assert list(out) == ["c.py::something else entirely"]


def test_compare_flags_new_and_increased_but_not_stale_as_failure():
    baseline = {"a.py::pd": 2, "old.py::gone": 1}
    current = {"a.py::pd": 3, "a.py::new": 1}
    new, increased, stale = gate.compare(current, baseline)
    assert new == {"a.py::new": 1}
    assert increased == {"a.py::pd": 1}
    assert stale == ["old.py::gone"]


def test_compare_is_clean_when_counts_match():
    current = {"a.py::pd": 2}
    assert gate.compare(current, dict(current)) == ({}, {}, [])


def test_load_baseline_refuses_a_missing_file(tmp_path):
    with pytest.raises(SystemExit):
        gate.load_baseline(str(tmp_path / "nope.json"))


def test_baseline_file_in_repo_is_wellformed_and_covers_the_known_files():
    data = json.loads((REPO_ROOT / gate.DEFAULT_BASELINE).read_text(encoding="utf-8"))
    assert data["total"] == sum(data["entries"].values())
    # The two files repaired on 2026-12-08 must not be back in the pin: if they
    # reappear, the fix regressed and the baseline was regenerated over it.
    assert not any(k.startswith("alpha_engine/enhanced_strategies.py::") for k in data["entries"])
    assert not any(k.startswith("alpha_engine/scanner.py::") for k in data["entries"])
