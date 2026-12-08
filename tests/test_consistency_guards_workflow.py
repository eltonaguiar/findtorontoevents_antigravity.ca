"""Contract tests for .github/workflows/verification-tests.yml (Consistency Guards).

The workflow used to be called "Verification Tests" while executing ten files;
the badge therefore claimed a suite result it never measured. These tests pin
the two halves of the fix:

  1. the published name says what the job is, and the job runs exactly the ten
     consistency guards declared once in GUARD_FILES;
  2. a ``--collect-only`` step measures the tree (collected count + every
     collection error) into the job summary, and it cannot turn the badge red --
     while a guard failure still fails the run.

The verdict logic is executed, not asserted from the YAML text: the step's own
``run:`` body is run under bash with the step outputs stubbed, because that is
where an exit code gets lost.
"""
from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
# Resolve bash explicitly: on Windows a bare "bash" can land on the WSL launcher
# in System32, which cannot open a C:/ path. On the Linux runner this is /bin/bash.
BASH = shutil.which("bash") or "bash"
WORKFLOW = REPO_ROOT / ".github" / "workflows" / "verification-tests.yml"

# The guards the gate has always run. Pinned here so a future edit that
# silently drops one (to make room for a full-suite run, say) fails the suite.
# 2026-12-08: the audit-dashboard push-backoff floor test joined the set, so a
# revert to the 15/45/120 s schedule now fails CI instead of shipping silently.
EXPECTED_GUARDS = [
    "tests/test_verify_peer_claims.py",
    "tests/test_capacity_model.py",
    "tests/test_edge_research_tally_consistency.py",
    "tests/test_pmc_promotion_consistency.py",
    "tests/test_check_dossier_citations.py",
    "tests/test_coverage_limits_doc.py",
    "tests/test_dossier_coverage_caveats.py",
    "tests/test_excluded_cohorts_summary.py",
    "tests/test_excluded_rows_wiring.py",
    "tests/test_check_excluded_summary.py",
    "tests/test_push_with_cadence_backoff.py",
]


@pytest.fixture(scope="module")
def workflow() -> dict:
    return yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def job(workflow) -> dict:
    assert list(workflow["jobs"]) == ["consistency-guards"]
    return workflow["jobs"]["consistency-guards"]


def _steps(job) -> list[dict]:
    return job["steps"]


def _on_block(workflow) -> dict:
    # PyYAML 6 parses the bare key `on` as the boolean True.
    return workflow.get("on", workflow.get(True))


# --------------------------------------------------------------------------- #
# name and scope
# --------------------------------------------------------------------------- #
def test_name_says_what_the_job_actually_is(workflow):
    assert workflow["name"] == "Consistency Guards"


def test_still_runs_on_push_and_dispatch_on_main(workflow):
    on = _on_block(workflow)
    assert "workflow_dispatch" in on
    assert on["push"]["branches"] == ["main"]
    assert on["pull_request"]["branches"] == ["main"]


def test_guard_set_is_declared_once_and_is_the_pinned_list(job):
    guards = job["env"]["GUARD_FILES"].split()
    assert guards == EXPECTED_GUARDS
    for rel in guards:
        assert (REPO_ROOT / rel).is_file(), f"guard file missing from the tree: {rel}"


def test_guard_step_expands_the_variable_instead_of_inlining_files(job):
    steps = [s for s in _steps(job) if "-m pytest" in s.get("run", "")]
    assert len(steps) == 1, "exactly one pytest invocation should run the guard set"
    run = steps[0]["run"]
    assert "pytest $GUARD_FILES" in run
    # No hard-coded guard path: a second copy of the list is how the executed set
    # and the published set drift apart.
    assert "tests/test_" not in run


def test_guard_step_keeps_running_every_pinned_file(job):
    """The scope fix must not weaken the gate: every pinned guard still executes."""
    run = next(s["run"] for s in _steps(job) if "pytest $GUARD_FILES" in s.get("run", ""))
    assert "-q" in run
    # Never skip/deselect the guards to make room for the measurement.
    assert "--deselect" not in run
    assert "-k " not in run


# --------------------------------------------------------------------------- #
# the measurement
# --------------------------------------------------------------------------- #
def test_a_collect_only_step_measures_the_tree(job):
    step = next((s for s in _steps(job) if "--collect-only" in s.get("run", "")), None)
    assert step is not None, "no --collect-only step: the tree is still unmeasured"
    run = step["run"]
    assert "tools/collect_test_inventory.py" in run
    assert "--collect-only tests/" in run
    assert "--summary-file \"$GITHUB_STEP_SUMMARY\"" in run
    # The measurement must not be able to redden the badge on a pre-existing
    # collection error; the tool's own exit code is reported separately.
    assert step.get("continue-on-error") is True


def test_guard_step_cannot_skip_the_measurement(job):
    """A failing guard must not hide the scope counts -- order + continue-on-error."""
    names = [s.get("name", "") for s in _steps(job)]
    guard_i = next(i for i, n in enumerate(names) if "consistency guards" in n.lower())
    scope_i = next(i for i, n in enumerate(names) if "collect-only" in n.lower())
    assert guard_i < scope_i
    assert _steps(job)[guard_i].get("continue-on-error") is True


def test_verdict_step_is_present_and_always_runs(job):
    verdict = next(s for s in _steps(job) if s.get("name") == "Verdict")
    assert verdict["if"] == "always()"
    assert verdict["env"]["GUARDS_RC"] == "${{ steps.guards.outputs.rc }}"
    assert verdict["env"]["SCOPE_RC"] == "${{ steps.scope.outputs.rc }}"
    # The step ids the verdict reads must exist.
    ids = {s.get("id") for s in _steps(job)}
    assert {"guards", "scope"} <= ids


# --------------------------------------------------------------------------- #
# the verdict logic, executed
# --------------------------------------------------------------------------- #
def _run_verdict(job, guards_rc: str | None, scope_rc: str | None,
                 tmp_path: Path) -> subprocess.CompletedProcess:
    """Execute the Verdict step's own bash with the step outputs stubbed.

    The body is written to a file rather than passed with ``-c``: on Windows the
    argv path mangles ``$VAR`` expansions, and GitHub's runner uses a script
    file anyway.
    """
    body = next(s["run"] for s in _steps(job) if s.get("name") == "Verdict")
    script = tmp_path / "verdict.sh"
    script.write_text(body, encoding="utf-8", newline="\n")
    env = dict(os.environ)
    env.pop("GUARDS_RC", None)
    env.pop("SCOPE_RC", None)
    if guards_rc is not None:
        env["GUARDS_RC"] = guards_rc
    if scope_rc is not None:
        env["SCOPE_RC"] = scope_rc
    # Forward slashes: the Windows bash used by local runs drops backslashes
    # from argv (no-op on the Linux runner).
    return subprocess.run([BASH, str(script).replace("\\", "/")],
                          capture_output=True, text=True, env=env, timeout=60)


def test_verdict_passes_when_guards_and_measurement_succeed(job, tmp_path):
    proc = _run_verdict(job, "0", "0", tmp_path)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "OK: consistency guards passed" in proc.stdout


def test_verdict_fails_the_job_when_a_guard_fails(job, tmp_path):
    proc = _run_verdict(job, "1", "0", tmp_path)
    assert proc.returncode == 1
    assert "::error::Consistency guards FAILED" in proc.stdout


def test_an_incomplete_measurement_warns_but_does_not_fail(job, tmp_path):
    proc = _run_verdict(job, "0", "2", tmp_path)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "::warning::Test-scope measurement was INCOMPLETE" in proc.stdout


def test_missing_guard_exit_code_fails_closed(job, tmp_path):
    """A step that never ran must not be read as a pass."""
    proc = _run_verdict(job, None, "0", tmp_path)
    assert proc.returncode == 1
    assert "::error::Consistency guards FAILED" in proc.stdout
