"""2-hour challenge: a hung loop must not eat the job and discard the results.

Evidence (2026-12-24)
---------------------
`2hour-challenge` (.github/workflows/2hour_challenge.yml) runs a real 120-minute loop
(`run_challenge(duration_minutes=120)`, one poll per `time.sleep(60)`), so a healthy run
is ~122 min against a 150 min job cap. The job had **no per-step wall-clock limit** and
`Commit results` carried **no `if:`**.

That matters because GitHub records a job that reaches its own `timeout-minutes` as
`cancelled`, not `failure` - no alert fires - and a skipped `Commit results` throws away
everything the two-hour loop already wrote to disk. run 49539214100 (12-15 12:24Z) is
`failure` after 1m inside "Install dependencies", and 48223421576 (12-09) is `cancelled`;
the shape is the same class already fixed for analyst-tracker in #2600.

What this module enforces
-------------------------
1. Structural: the job cap is large enough for a full 120 min loop plus setup and the
   push backoff; the challenge step declares its own `timeout-minutes` smaller than the
   job cap; it wraps the command in `timeout Ns`, disarms `bash -e` first, and treats
   exit 124 as a named warning while still failing on any other non-zero exit;
   `Commit results` carries `if: always()`.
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
WORKFLOW = ROOT / ".github" / "workflows" / "2hour_challenge.yml"

JOB = "execute-challenge"
CHALLENGE_STEP = "Run 2-hour trading challenge"

#: A healthy run is ~122 min (120 min loop + setup); the cap must clear that with room
#: for a cold pip cache and the commit/push backoff rather than sitting just above it.
MIN_JOB_CAP_MINUTES = 165


@pytest.fixture(scope="module")
def job() -> dict:
    wf = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
    return wf["jobs"][JOB]


def _step(job: dict, name: str) -> dict:
    for step in job["steps"]:
        if step.get("name") == name:
            return step
    raise AssertionError(f"step {name!r} is missing from the workflow")


# ---------------------------------------------------------------------------
# Structural
# ---------------------------------------------------------------------------


def test_job_cap_clears_a_full_120_minute_loop(job):
    cap = job["timeout-minutes"]
    assert cap >= MIN_JOB_CAP_MINUTES, (
        f"job cap is {cap} min; the loop alone is 120 min (measured 122 min per run) and "
        "a cold pip cache plus the push backoff sit on top, so a tighter cap kills a "
        "working run and GitHub reports it as `cancelled` with no alert"
    )


def test_challenge_step_has_its_own_wall_clock_cap(job):
    step = _step(job, CHALLENGE_STEP)
    assert step.get("timeout-minutes"), (
        f"{CHALLENGE_STEP!r} has no step timeout-minutes, so a hung loop can only be "
        "stopped by the job cap - which cancels the whole run and skips the commit"
    )
    assert step["timeout-minutes"] < job["timeout-minutes"], (
        "the step cap must be smaller than the job cap, otherwise the step never gets "
        "to report a named warning before the job is killed"
    )


def test_challenge_step_wraps_its_command_in_timeout(job):
    run = _step(job, CHALLENGE_STEP)["run"]
    first = [ln.strip() for ln in run.splitlines() if ln.strip()][:3]
    assert first[0] == "set +e", (
        "the challenge step must disarm `bash -e` first, or the timeout's non-zero exit "
        f"kills the step before its rc branch can run; got {first[0]!r}"
    )
    assert any(
        ln.startswith("timeout ") and ln.split()[1].endswith("s") and "real_2hour_challenge.py" in ln
        for ln in first
    ), f"the challenge never runs under `timeout Ns`; found {first!r}"


def test_challenge_step_reports_timeout_but_fails_real_errors(job):
    run = _step(job, CHALLENGE_STEP)["run"]
    assert "rc=$?" in run, "the challenge step does not capture the command's exit code"
    assert "-eq 124" in run, (
        "the challenge step does not special-case exit 124 (timeout(1)), so a stop would "
        "be indistinguishable from a crash"
    )
    assert "::warning" in run, "the challenge step stops silently on a timeout - no annotation"
    assert 'exit "$rc"' in run, (
        "the challenge step swallows ANY non-zero exit as green; only 124 may be "
        "downgraded to a warning"
    )


def test_step_timeout_is_long_enough_for_the_real_loop(job):
    """The guard must sit ABOVE 120 min, or it becomes the thing that kills a healthy run."""
    step = _step(job, CHALLENGE_STEP)
    assert step["timeout-minutes"] >= 125, (
        f"step cap is {step['timeout-minutes']} min but the loop is 120 min; a guard below "
        "the loop length would stop every healthy run"
    )


def test_commit_runs_even_when_the_challenge_did_not_finish(job):
    commit = _step(job, "Commit results")
    assert str(commit.get("if", "")).replace(" ", "") == "always()", (
        "Commit results must carry `if: always()`; without it a timed-out or errored "
        "challenge skips the commit and up to 120 minutes of results written to disk "
        "are lost"
    )


def test_commit_warns_when_there_is_nothing_to_stage(job):
    """A run that produced no artefacts must not look like a clean success."""
    run = _step(job, "Commit results")["run"]
    assert "::warning" in run, (
        "a run that wrote neither REAL_CHALLENGE_RESULTS.json nor REAL_CHALLENGE_FINAL.md "
        "commits nothing and still reports green; it must say so with a warning"
    )
    assert "staged" in run, "the commit step cannot report what it staged"


# ---------------------------------------------------------------------------
# Behavioural - run the real guard idiom through a shell
# ---------------------------------------------------------------------------

GUARD_TEMPLATE = """set +e
timeout {secs}s bash -c '{cmd}'
rc=$?
if [ "$rc" -eq 124 ]; then
  echo "::warning title=demo-timeout::stopped after {secs}s (timeout exit 124)"
elif [ "$rc" -ne 0 ]; then
  echo "::error title=demo::challenge exited $rc"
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


def test_guard_survives_a_hung_loop_and_warns(tmp_path):
    proc = _run_guard(tmp_path, "sleep 10", secs=1)
    assert proc.returncode == 0, (
        f"a hung loop still failed the step (rc={proc.returncode}); the guard exists so "
        f"the job continues to the commit. stderr={proc.stderr!r}"
    )
    assert "::warning" in proc.stdout
    assert "title=demo-timeout" in proc.stdout


def test_guard_still_fails_a_real_error(tmp_path):
    proc = _run_guard(tmp_path, "exit 3", secs=5)
    assert proc.returncode == 3, (
        "a genuine crash must still fail the step; only exit 124 may be "
        f"downgraded. got rc={proc.returncode}"
    )
    assert "::error" in proc.stdout


def test_guard_lets_a_clean_run_through(tmp_path):
    proc = _run_guard(tmp_path, "echo challenge-ok", secs=5)
    assert proc.returncode == 0
    assert "challenge-ok" in proc.stdout
    assert "::warning" not in proc.stdout
    assert "::error" not in proc.stdout


if __name__ == "__main__":  # pragma: no cover
    sys.exit(pytest.main([__file__, "-v"]))
