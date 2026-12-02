"""Tests for tools/gha_dead_gate_scan.py.

The scanner's whole value is that it does not cry wolf: a gate reported dead
has to be dead, and a step that writes its output through the normal
`echo "name=value" >> $GITHUB_OUTPUT` idiom must never be reported as silent.
"""

import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tools import gha_dead_gate_scan as scan  # noqa: E402


def _write(tmp_path, name, body):
    path = tmp_path / name
    path.write_text(body)
    return str(path)


def test_step_writing_output_via_echo_is_not_flagged(tmp_path):
    """The `echo "mode=..."` idiom must be recognised (escaped quotes in JSON)."""
    path = _write(tmp_path, "ok.yml", """
on:
  schedule:
    - cron: '0 */2 * * *'
jobs:
  scan:
    runs-on: ubuntu-latest
    steps:
      - id: mode
        run: |
          echo "mode=full-cycle" >> $GITHUB_OUTPUT
      - name: only in full cycle
        if: steps.mode.outputs.mode == 'full-cycle'
        run: echo hi
""")
    assert scan.scan_file(path) == []


def test_missing_step_id_is_flagged(tmp_path):
    path = _write(tmp_path, "bad.yml", """
on:
  push:
jobs:
  scan:
    runs-on: ubuntu-latest
    steps:
      - name: gated
        if: steps.nope.outputs.mode == 'scan'
        run: echo hi
""")
    findings = scan.scan_file(path)
    assert [f["class"] for f in findings] == ["missing_step"]
    assert "nope" in findings[0]["detail"]


def test_step_that_never_writes_the_output_is_flagged(tmp_path):
    path = _write(tmp_path, "never.yml", """
on:
  push:
jobs:
  scan:
    runs-on: ubuntu-latest
    steps:
      - id: check
        run: echo "something=1" >> $GITHUB_OUTPUT
      - name: gated
        if: steps.check.outputs.has_data == 'true'
        run: echo hi
""")
    findings = scan.scan_file(path)
    assert [f["class"] for f in findings] == ["missing_step"]
    assert "has_data" in findings[0]["detail"]


def test_workflow_call_inputs_are_legitimate(tmp_path):
    """`inputs.X` under workflow_call is real, not a dead gate."""
    path = _write(tmp_path, "called.yml", """
on:
  workflow_call:
    inputs:
      pre-run:
        type: boolean
jobs:
  scan:
    runs-on: ubuntu-latest
    steps:
      - name: gated
        if: inputs.pre-run
        run: echo hi
""")
    assert scan.scan_file(path) == []


def test_single_quoted_echo_output_is_recognised(tmp_path):
    """`echo 'name=false' >> $GITHUB_OUTPUT` is a real write (single quotes)."""
    path = _write(tmp_path, "sq.yml", """
on:
  push:
jobs:
  scan:
    runs-on: ubuntu-latest
    steps:
      - id: dbcheck
        run: |
          if [ -z "$DB" ]; then echo 'has_db=false' >> $GITHUB_OUTPUT; else echo 'has_db=true' >> $GITHUB_OUTPUT; fi
      - name: gated
        if: steps.dbcheck.outputs.has_db == 'true'
        run: echo hi
""")
    assert scan.scan_file(path) == []


def test_python_write_output_idiom_is_recognised(tmp_path):
    """`f.write(f"name={v}")` to GITHUB_OUTPUT is a real output write."""
    path = _write(tmp_path, "pyout.yml", """
on:
  push:
jobs:
  scan:
    runs-on: ubuntu-latest
    steps:
      - id: check
        run: |
          python3 - <<'PY'
          import os
          needs = True
          with open(os.environ['GITHUB_OUTPUT'], 'a') as f:
              f.write(f"needs_training={str(needs).lower()}\\n")
          PY
      - name: gated
        if: steps.check.outputs.needs_training == 'true'
        run: echo hi
""")
    assert scan.scan_file(path) == []


def test_schedule_mismatch_with_dispatch_fallback_is_its_own_class(tmp_path):
    path = _write(tmp_path, "sched_fallback.yml", """
on:
  schedule:
    - cron: '33 * * * *'
  workflow_dispatch:
jobs:
  scan:
    runs-on: ubuntu-latest
    steps:
      - name: gated
        if: contains(github.event.schedule, '3 4') || github.event_name == 'workflow_dispatch'
        run: echo hi
""")
    findings = scan.scan_file(path)
    assert [f["class"] for f in findings] == ["schedule_never_matches"]
    assert "manual dispatch" in findings[0]["detail"]


def test_undeclared_input_is_flagged(tmp_path):
    path = _write(tmp_path, "input.yml", """
on:
  push:
jobs:
  scan:
    runs-on: ubuntu-latest
    steps:
      - name: gated
        if: github.event.inputs.dry_run != 'true'
        run: echo hi
""")
    findings = scan.scan_file(path)
    assert [f["class"] for f in findings] == ["dispatch_only"]


def test_schedule_gate_without_matching_cron_is_flagged(tmp_path):
    path = _write(tmp_path, "sched.yml", """
on:
  schedule:
    - cron: '33 * * * *'
jobs:
  scan:
    runs-on: ubuntu-latest
    steps:
      - name: gated
        if: contains(github.event.schedule, '3 4')
        run: echo hi
""")
    findings = scan.scan_file(path)
    assert [f["class"] for f in findings] == ["missing_schedule"]


def test_matching_cron_is_not_flagged(tmp_path):
    path = _write(tmp_path, "sched_ok.yml", """
on:
  schedule:
    - cron: '3 4 * * *'
jobs:
  scan:
    runs-on: ubuntu-latest
    steps:
      - name: gated
        if: contains(github.event.schedule, '3 4')
        run: echo hi
""")
    assert scan.scan_file(path) == []


def test_unreadable_yaml_is_reported_not_guessed(tmp_path):
    path = _write(tmp_path, "broken.yml", "on: [unclosed\n")
    findings = scan.scan_file(path)
    assert findings and findings[0]["class"] == "UNREADABLE"


def test_missing_workflow_dir_exits_nonzero(tmp_path):
    assert scan.main(["--workflows", str(tmp_path / "nope")]) == 2
