"""Tests for Q11 (dispatch-default-shadows-var) in tools/gha_quality_framework.py.

The defect this rule exists for, measured 2026-12-01 on sign-coherence-gate.yml:

  cron 04:46  BASELINE=0    (from vars.SIGN_FLIP_BASELINE)  1 flip -> FAILURE  (correct)
  dispatch 14:57  BASELINE=367 (input default won)           1 flip -> SUCCESS  (false green)

One commit, two conclusions, and nothing in either log said which baseline had been
used. These tests pin the detection so the idiom cannot come back silently.
"""
import importlib.util
import sys
from pathlib import Path

import pytest

yaml = pytest.importorskip("yaml", reason="gha_quality_framework needs PyYAML")

REPO_ROOT = Path(__file__).resolve().parent.parent
MODULE_PATH = REPO_ROOT / "tools" / "gha_quality_framework.py"


def _load():
    spec = importlib.util.spec_from_file_location("gha_quality_framework", MODULE_PATH)
    module = importlib.util.module_from_spec(spec)
    # dataclasses resolves the defining module through sys.modules while decorating
    # Workflow; without this registration exec_module raises
    # "'NoneType' object has no attribute '__dict__'".
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


gha = _load()


def _wf(name, text):
    wf = gha.Workflow(path=f"<fixture:{name}>")
    wf.data = yaml.safe_load(text) or {}
    gha.inventory(wf)
    return wf


NON_EMPTY_DEFAULT = """
name: shadow
on:
  workflow_dispatch:
    inputs:
      baseline:
        required: false
        default: "367"
  schedule:
    - cron: "33 4 * * *"
jobs:
  gate:
    runs-on: ubuntu-latest
    timeout-minutes: 5
    steps:
      - name: Gate decision
        env:
          BASELINE: ${{ github.event.inputs.baseline || vars.SIGN_FLIP_BASELINE || '367' }}
        run: echo "$BASELINE"
"""

EMPTY_DEFAULT = NON_EMPTY_DEFAULT.replace('default: "367"', 'default: ""').replace("shadow", "no-shadow")

NO_FALLBACK = """
name: no-fallback
on:
  workflow_dispatch:
    inputs:
      baseline:
        required: false
        default: "367"
jobs:
  gate:
    runs-on: ubuntu-latest
    timeout-minutes: 5
    steps:
      - name: Gate decision
        env:
          BASELINE: ${{ github.event.inputs.baseline }}
        run: echo "$BASELINE"
"""


def test_non_empty_default_shadows_the_variable():
    findings = gha.q11_dispatch_default_shadows_var([_wf("shadow", NON_EMPTY_DEFAULT)])
    assert len(findings) == 1
    assert findings[0]["rule"] == "Q11"
    assert findings[0]["evidence"] == "default=367"
    assert "shadowing" in findings[0]["detail"]


def test_empty_default_leaves_the_variable_reachable():
    """The control: identical workflow, `default: ""`, nothing to report."""
    assert gha.q11_dispatch_default_shadows_var([_wf("no-shadow", EMPTY_DEFAULT)]) == []


def test_a_bare_input_without_a_vars_fallback_is_not_a_shadow():
    """No `|| vars.` in the expression means the variable was never in the chain."""
    assert gha.q11_dispatch_default_shadows_var([_wf("no-fallback", NO_FALLBACK)]) == []


def test_q11_is_advisory_so_it_cannot_break_the_build():
    """A permissive-but-safe default is legitimate; the rule reports, it does not gate."""
    assert gha.RULES["Q11"]["severity"] not in gha.BLOCKING_SEVERITIES


def test_q11_reads_the_plain_inputs_context_too():
    text = NON_EMPTY_DEFAULT.replace("github.event.inputs.baseline", "inputs.baseline")
    findings = gha.q11_dispatch_default_shadows_var([_wf("shadow", text)])
    assert [f["detail"].split("'")[1] for f in findings] == ["baseline"]


def test_self_test_covers_every_declared_rule():
    ok, log = gha.self_test()
    assert ok, "\n".join(log)
    for rule in gha.RULES:
        assert any(line.startswith(f"{rule}:") for line in log), f"{rule} has no self-test"
