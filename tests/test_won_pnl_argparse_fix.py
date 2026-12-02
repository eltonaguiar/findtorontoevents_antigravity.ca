"""Regression tests for the won-pnl contradiction backfill fix (2026-12-02).

Three distinct defects were found in the on-demand
`.github/workflows/won-pnl-contradiction-backfill.yml` path:

A. FATAL - the workflow passed a bare `false` positional argument to
   `tools/audit_won_picks_auto.py`, whose argparse declares only `--apply`
   and `--report`. Every default dispatch died with
   ``error: unrecognized arguments: false`` and exit code 2.

B. DEAD CODE - the workflow set ``DRY_RUN="--dry-run-only"`` and never used
   it. The script defines no such flag, so wiring it up would reintroduce A.

C. LATENT - ``run()`` returned before writing the JSON report when the ledger
   was already clean, so the ``upload-artifact`` step matched no files on a
   healthy run.

These tests pin A and C. B is covered by asserting the flag is gone.
"""
import ast
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
SCRIPT = REPO / "tools" / "audit_won_picks_auto.py"
WORKFLOW = REPO / ".github" / "workflows" / "won-pnl-contradiction-backfill.yml"


def _script_source():
    return SCRIPT.read_text(encoding="utf-8")


def _workflow_source():
    return WORKFLOW.read_text(encoding="utf-8")


# --------------------------------------------------------------------------
# A. The argparse surface and the workflow must agree.
# --------------------------------------------------------------------------
def test_script_declares_only_apply_and_report_flags():
    """The script must not silently gain positionals the YAML does not know."""
    tree = ast.parse(_script_source())
    parser_args = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            if node.func.attr == "add_argument":
                for arg in node.args:
                    if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                        parser_args.append(arg.value)

    assert "--apply" in parser_args, "expected --apply to remain declared"
    assert "--report" in parser_args, "expected --report to remain declared"
    # Any bare positional would accept the string "false" and hide defect A.
    positionals = [a for a in parser_args if not a.startswith("-")]
    assert positionals == [], (
        "unexpected positional argument(s) %r would mask the bare-'false' bug"
        % (positionals,)
    )


def test_workflow_does_not_pass_bare_boolean_literal():
    """APPLY must start empty; a literal 'false' is a fatal positional."""
    src = _workflow_source()
    offenders = []
    for lineno, line in enumerate(src.splitlines(), start=1):
        stripped = line.strip()
        if stripped.startswith("#"):
            continue
        if 'APPLY="false"' in stripped or "APPLY='false'" in stripped:
            offenders.append((lineno, stripped))
    assert offenders == [], (
        'APPLY must be initialised to "" not "false" - offenders: %r' % (offenders,)
    )


def test_workflow_does_not_reference_undefined_dry_run_only_flag():
    """DRY_RUN='--dry-run-only' is dead code; the script has no such flag."""
    # Only executable lines matter - the fix carries an explanatory comment
    # that intentionally names the removed flag so future readers know why.
    code_lines = [
        ln for ln in _workflow_source().splitlines() if not ln.strip().startswith("#")
    ]
    code = "\n".join(code_lines)
    assert "--dry-run-only" not in code, (
        "--dry-run-only is not a flag of tools/audit_won_picks_auto.py; "
        "passing it would crash exactly like the old bare 'false'"
    )


# --------------------------------------------------------------------------
# C. A clean ledger must still produce the artifact.
# --------------------------------------------------------------------------
class _FakeCursor:
    """Minimal pymysql cursor stand-in: COUNT(*) always returns 0."""

    def __init__(self):
        self.executed = []

    def execute(self, sql, params=None):
        self.executed.append(sql)

    def fetchone(self):
        return {"cnt": 0}

    def fetchall(self):
        return []


class _FakeConn:
    def __init__(self):
        self._cursor = _FakeCursor()

    def cursor(self):
        return self._cursor


def test_clean_run_writes_report(tmp_path, monkeypatch):
    """run() with zero bad rows must still write the JSON report."""
    sys.path.insert(0, str(REPO))
    module = pytest.importorskip(
        "tools.audit_won_picks_auto",
        reason="module lives under tools/ which needs REPO on sys.path",
    )

    report = tmp_path / "nested" / "won_pnl_contradiction_dryrun_TEST.json"
    rc = module.run(_FakeConn(), apply=False, report_path=str(report))

    assert rc == 0
    assert report.exists(), (
        "clean run produced no report file - the upload-artifact step would "
        "match no files"
    )

    import json

    payload = json.loads(report.read_text(encoding="utf-8"))
    assert payload["total_bad_rows"] == 0
    assert payload["status"] == "clean"
    assert payload["sample"] == []
