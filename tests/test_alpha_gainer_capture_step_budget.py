"""ALPHA ENGINE Gainer Capture: a slow runner must not silently cancel the run.

Evidence (2026-12-28)
---------------------
`ALPHA ENGINE Gainer Capture (15min)` (.github/workflows/alpha-gainer-capture.yml) had a
JOB-level `timeout-minutes: 12` and no per-step wall-clock cap. Three runs were
recorded `cancelled`:

  run 52376728339  2026-12-28 20:14Z  Set up Python took 10m44s -> Cache pip cancelled 12m03s
  run 52397007402  2026-12-28 22:14Z  Set up Python took 10m19s -> cancelled during Post Cache
  run 51632259553  2026-12-24 17:14Z  cancelled inside "Push with retry"

GitHub records a job that reaches its own `timeout-minutes` as **cancelled**, not
`failure`, so the failure digest never fires; and on runs 52376728339 the
"Run Gainer Capture Strategy" step was SKIPPED entirely - the 30-min cycle produced
no data at all.

Fix: job cap 12 -> 25 min, setup-python step gets its own timeout-minutes 15 (the
slow step was always setup-python), and the scan step wraps its command in
`timeout Ns` with an explicit 124 branch so a hung scan warns instead of being
cancelled. Non-zero exits other than 124 still fail the step.

What this module enforces
-------------------------
1. Structural: job cap >= 18; the two risky steps each declare timeout-minutes;
   the scan step disarms `bash -e` (set +e), wraps its command in `timeout Ns`,
   captures rc, special-cases 124 with a ::warning, and re-exits any other rc.
2. Behavioural: the exact guard idiom the workflow uses runs under a real shell,
   once on a command that overruns the limit (must exit 0 and warn) and once on a
   command that fails normally (must still exit non-zero).
"""
from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github" / "workflows" / "alpha-gainer-capture.yml"
SCAN_STEP = "Run Gainer Capture Strategy"
SETUP_STEP = "Set up Python"


@pytest.fixture(scope="module")
def job() -> dict:
    wf = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
    return wf["jobs"]["gainer-capture"]


def _step(job: dict, name: str) -> dict:
    for step in job["steps"]:
        if step.get("name") == name:
            return step
    raise AssertionError(f"step {name!r} is missing from the workflow")


def test_job_cap_leaves_room_for_a_slow_setup(job):
    cap = job["timeout-minutes"]
    assert cap >= 18, (
        f"job cap is {cap} min; setup-python alone has taken 10m44s (run 52376728339), "
        "so a 12 min cap cancels the run before the scan step runs"
    )


def test_slow_setup_step_has_its_own_timeout(job):
    step = _step(job, SETUP_STEP)
    assert step.get("timeout-minutes"), (
        "Set up Python has no step timeout-minutes; it is the step that overran "
        "(10m44s on run 52376728339)"
    )
    assert step["timeout-minutes"] < job["timeout-minutes"]


def test_scan_step_has_a_wall_clock_cap(job):
    step = _step(job, SCAN_STEP)
    assert step.get("timeout-minutes"), (
        f"{SCAN_STEP!r} has no timeout-minutes, so a hung scan is only stopped by the "
        "job cap - which GitHub records as `cancelled`, with commit/push skipped"
    )
    assert step["timeout-minutes"] < job["timeout-minutes"]


def test_scan_step_wraps_its_command_in_timeout(job):
    run = _step(job, SCAN_STEP)["run"]
    assert "set +e" in run, "the step must disarm `bash -e` before running its guarded command"
    assert "timeout " in run and "s python alpha_engine/gainer_capture_strategy.py" in run, (
        "the scan command is not run under `timeout Ns`"
    )


def test_scan_step_reports_timeout_but_fails_real_errors(job):
    run = _step(job, SCAN_STEP)["run"]
    assert "rc=$?" in run
    assert "-eq 124" in run
    assert "::warning" in run
    assert 'exit "$rc"' in run, "any non-zero exit other than 124 must stay loud"


# ---------------------------------------------------------------------------
# Behavioural - run the real guard idiom through a shell
# ---------------------------------------------------------------------------

GUARD_TEMPLATE = """set +e
timeout {secs}s bash -c '{cmd}'
rc=$?
if [ "$rc" -eq 124 ]; then
  echo "::warning title=demo-timeout::stopped after {secs}s (timeout exit 124)"
elif [ "$rc" -ne 0 ]; then
  echo "::error title=demo::scanner exited $rc"
  exit "$rc"
fi
"""


def _run(script: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["bash", "-e", "-c", script], capture_output=True, text=True, timeout=30
    )


def test_guard_downgrades_only_exit_124_to_a_warning():
    proc = _run(GUARD_TEMPLATE.format(secs=1, cmd="sleep 5"))
    assert proc.returncode == 0, proc.stderr
    assert "::warning" in proc.stdout


def test_guard_keeps_real_failures_loud():
    proc = _run(GUARD_TEMPLATE.format(secs=5, cmd="exit 3"))
    assert proc.returncode == 3, (proc.returncode, proc.stdout, proc.stderr)
    assert "::error" in proc.stdout
