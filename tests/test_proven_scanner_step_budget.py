"""Proven Strategies Scanner: a stuck scanner must not eat the whole job.

Evidence (2026-12-24)
---------------------
`Proven Strategies Scanner` (.github/workflows/proven-strategies-scanner.yml) had a
JOB-level `timeout-minutes: 8` and no per-step limit. 7 of its last 40 runs were
`cancelled`, every one of them inside a scanner step:

  run 51549821610  step 7 (Relative Strength)  08:54:57 -> 09:01:58  (job 08:53:45 -> 09:02:00)
  run 51512921545  step 7 (Relative Strength)  04:53:51 -> 05:02:06
  run 50747032689  step 7 (Relative Strength)
  run 50851242419  step 8 (Proven Strategies Engine)

GitHub reports a job that reaches its own `timeout-minutes` as **cancelled**, not
`failure`, so the failure digest never fires; and because the `Commit results` step
has no `if:`, it was SKIPPED, throwing away the pick files the scanners that had
already finished wrote to disk. The runs that do finish take ~5-6 min, so 8 was
not a generous cap to begin with.

What this module enforces
-------------------------
1. Structural: the job cap is >= 20 min; each network-bound scanner step declares its
   own `timeout-minutes`; each wraps its command in `timeout Ns`; each handles the 124
   exit code; `Commit results` carries `if: always()`.
2. Behavioural: the exact guard idiom the workflow uses is executed by a real shell,
   once with a command that overruns the limit (must survive, exit 0, warn) and once
   with a command that fails normally (must still fail, so real errors stay visible).
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github" / "workflows" / "proven-strategies-scanner.yml"

SCANNER_STEPS = [
    "Run RSI Capitulation Scanner",
    "Run Beaten Majors Scanner",
    "Run Relative Strength Recovery Scanner",
    "Run Proven Strategies Engine (VWAP Scalper Pro, RSI-BB, TSMOM)",
]


@pytest.fixture(scope="module")
def job() -> dict:
    wf = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
    return wf["jobs"]["scan"]


def _step(job: dict, name: str) -> dict:
    for step in job["steps"]:
        if step.get("name") == name:
            return step
    raise AssertionError(f"step {name!r} is missing from the workflow")


# ---------------------------------------------------------------------------
# Structural
# ---------------------------------------------------------------------------


def test_job_cap_leaves_room_for_a_slow_scan(job):
    cap = job["timeout-minutes"]
    assert cap >= 20, (
        f"job cap is {cap} min; a healthy run already takes ~6 min, so an 8 min cap "
        "kills a slow scan mid-step and GitHub reports it as `cancelled`"
    )


@pytest.mark.parametrize("name", SCANNER_STEPS)
def test_scanner_step_has_its_own_wall_clock_cap(job, name):
    step = _step(job, name)
    assert step.get("timeout-minutes"), (
        f"{name!r} has no step timeout-minutes, so a hung API call can only be stopped "
        "by the job cap - which cancels the whole run"
    )
    assert step["timeout-minutes"] < job["timeout-minutes"], (
        f"{name!r}'s step cap must be smaller than the job cap, otherwise the step "
        "never gets to report a named warning before the job is killed"
    )


@pytest.mark.parametrize("name", SCANNER_STEPS)
def test_scanner_step_wraps_its_command_in_timeout(job, name):
    run = _step(job, name)["run"]
    first = [ln.strip() for ln in run.splitlines() if ln.strip()][:3]
    assert first[0] == "set +e", (
        f"{name!r} must disarm `bash -e` first, or the timeout's non-zero exit kills "
        f"the step before its rc branch can run; got {first[0]!r}"
    )
    assert any(ln.startswith("timeout ") and ln.split()[1].endswith("s") for ln in first), (
        f"{name!r} never runs its scanner under `timeout Ns`; found {first!r}"
    )


@pytest.mark.parametrize("name", SCANNER_STEPS)
def test_scanner_step_reports_timeout_but_fails_real_errors(job, name):
    run = _step(job, name)["run"]
    assert 'rc=$?' in run, f"{name!r} does not capture the command's exit code"
    assert "-eq 124" in run, (
        f"{name!r} does not special-case exit 124 (timeout(1)), so a stop would be "
        "indistinguishable from a crash"
    )
    assert "::warning" in run, f"{name!r} stops silently on a timeout - no annotation"
    assert 'exit "$rc"' in run, (
        f"{name!r} swallows ANY non-zero exit as green; only 124 may be downgraded "
        "to a warning"
    )


def test_commit_runs_even_when_a_scanner_did_not_finish(job):
    commit = _step(job, "Commit results")
    assert str(commit.get("if", "")).replace(" ", "") == "always()", (
        "Commit results must carry `if: always()`; without it a timed-out scanner "
        "skips the commit and every pick already written to disk is lost (runs "
        "51549821610, 51512921545, 50747032689)"
    )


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


def _run_guard(tmp_path: Path, body: str, secs: int = 1) -> subprocess.CompletedProcess:
    script = tmp_path / "guard.sh"
    script.write_text(GUARD_TEMPLATE.format(secs=secs, cmd=body), encoding="utf-8")
    # -e mirrors the runner's default `bash -e`; the guard must survive under it.
    return subprocess.run(
        ["bash", "-e", str(script)],
        capture_output=True,
        text=True,
        timeout=30,
    )


def test_guard_survives_a_hung_scanner_and_warns(tmp_path):
    proc = _run_guard(tmp_path, "sleep 10", secs=1)
    assert proc.returncode == 0, (
        f"a hung scanner still failed the step (rc={proc.returncode}); the guard exists "
        f"so the job continues to the commit. stderr={proc.stderr!r}"
    )
    assert "::warning" in proc.stdout
    assert "title=demo-timeout" in proc.stdout


def test_guard_still_fails_a_real_error(tmp_path):
    proc = _run_guard(tmp_path, "exit 3", secs=5)
    assert proc.returncode == 3, (
        "a genuine scanner crash must still fail the step; only exit 124 may be "
        f"downgraded. got rc={proc.returncode}"
    )
    assert "::error" in proc.stdout


def test_guard_lets_a_clean_run_through(tmp_path):
    proc = _run_guard(tmp_path, "echo picks-ok", secs=5)
    assert proc.returncode == 0
    assert "picks-ok" in proc.stdout
    assert "::warning" not in proc.stdout
    assert "::error" not in proc.stdout


if __name__ == "__main__":  # pragma: no cover
    sys.exit(pytest.main([__file__, "-v"]))
