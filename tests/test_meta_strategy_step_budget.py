"""Meta-Strategy Permutation Engine: one slow step must not discard the whole run.

Evidence (2026-12-27)
---------------------
`.github/workflows/meta-strategy.yml` had a JOB-level `timeout-minutes: 30` and no
per-step limit, while `Run evolutionary genome optimization` alone legitimately
takes ~26-28 min:

  run 51986094491  genome 17:59:16 -> 18:25:57  (26m41s)  job SUCCESS
  run 52028165661  genome 23:59:25 -> 00:27:44  (28m19s)  job CANCELLED

GitHub records a job that reaches its own `timeout-minutes` as **cancelled**, not
`failure`, so the failure digest never fires; and `Commit results` had no `if:`,
so it was SKIPPED and every artifact the earlier steps produced was thrown away
(swarm, stress tests and the dashboard never ran either).

What this module enforces
-------------------------
1. Structural: the job cap leaves room for a slow genome run; each heavy step
   declares its own `timeout-minutes`; each wraps its command in `timeout Ns`;
   each handles the 124 exit code but still fails on any other non-zero exit;
   `Commit results` carries `if: always()`.
2. Behavioural: the exact guard idiom the workflow uses is executed by a real
   shell under `bash -e` - a hung command must survive with a named warning, a
   real error must still fail, a clean run must pass untouched.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github" / "workflows" / "meta-strategy.yml"

HEAVY_STEPS = [
    "Run evolutionary genome optimization",
    "Run swarm consensus optimization",
    "Run nightmare stress tests",
]


@pytest.fixture(scope="module")
def job() -> dict:
    wf = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
    return wf["jobs"]["meta-strategy"]


def _step(job: dict, name: str) -> dict:
    for step in job["steps"]:
        if step.get("name") == name:
            return step
    raise AssertionError(f"step {name!r} is missing from the workflow")


# ---------------------------------------------------------------------------
# Structural
# ---------------------------------------------------------------------------


def test_job_cap_leaves_room_for_a_slow_genome_run(job):
    cap = job["timeout-minutes"]
    assert cap >= 60, (
        f"job cap is {cap} min; genome alone runs ~26-28 min and the rest of the job "
        "needs room too - at 30 the cap cancelled run 52028165661 mid-step"
    )


@pytest.mark.parametrize("name", HEAVY_STEPS)
def test_heavy_step_has_its_own_wall_clock_cap(job, name):
    step = _step(job, name)
    assert step.get("timeout-minutes"), (
        f"{name!r} has no step timeout-minutes, so only the job cap can stop it - "
        "which cancels the whole run"
    )
    assert step["timeout-minutes"] < job["timeout-minutes"], (
        f"{name!r}'s step cap must be smaller than the job cap so it can report a "
        "named warning before the job is killed"
    )


@pytest.mark.parametrize("name", HEAVY_STEPS)
def test_heavy_step_wraps_its_command_in_timeout(job, name):
    run = _step(job, name)["run"]
    lines = [ln.strip() for ln in run.splitlines() if ln.strip() and not ln.strip().startswith("#")]
    timeout_at = next(
        (i for i, ln in enumerate(lines) if ln.startswith("timeout ") and ln.split()[1].endswith("s")),
        None,
    )
    assert timeout_at is not None, f"{name!r} never runs its command under `timeout Ns`; found {lines!r}"
    assert lines[timeout_at - 1] == "set +e", (
        f"{name!r} must disarm `bash -e` right before the timeout, or the timeout's "
        f"non-zero exit kills the step before its rc branch runs; got {lines[timeout_at - 1]!r}"
    )


@pytest.mark.parametrize("name", HEAVY_STEPS)
def test_heavy_step_reports_timeout_but_fails_real_errors(job, name):
    run = _step(job, name)["run"]
    assert "rc=$?" in run, f"{name!r} does not capture the command's exit code"
    assert "-eq 124" in run, (
        f"{name!r} does not special-case exit 124 (timeout(1)), so a stop is "
        "indistinguishable from a crash"
    )
    assert "::warning" in run, f"{name!r} stops silently on a timeout - no annotation"
    assert 'exit "$rc"' in run, (
        f"{name!r} swallows ANY non-zero exit as green; only 124 may be downgraded"
    )


def test_commit_pull_has_a_cap_above_the_measured_fetch(job):
    """The merge pull must get more than the 75 s default: a depth-1 fetch took 79 s.

    Measured from gx10 on 2026-12-27: `git fetch --depth=1 origin main` on this repo
    took 79.06 s. With the default 75 s cap every attempt died mid-fetch and the
    step failed after 5 retries (runs 52016257616, 52065756116, 52068096832).
    """
    commit = _step(job, "Commit results")
    env = commit.get("env") or {}
    cap = int(str(env.get("GIT_PULL_TIMEOUT", "75")))
    assert cap >= 120, (
        f"Commit results runs its merge pull with GIT_PULL_TIMEOUT={cap}s; the measured "
        "depth-1 fetch alone was 79 s, so the cap must leave real headroom"
    )
    run = commit["run"]
    assert 'timeout -k 10 "${GIT_PULL_TIMEOUT:-75}" git pull' in run, (
        "the pull must keep using the capped form the repo-wide guard requires"
    )


def test_commit_runs_even_when_a_step_did_not_finish(job):
    commit = _step(job, "Commit results")
    assert str(commit.get("if", "")).replace(" ", "") == "always()", (
        "Commit results must carry `if: always()`; without it a failed or cancelled "
        "step skips the commit and every artifact written to disk is lost "
        "(run 52028165661)"
    )


# ---------------------------------------------------------------------------
# Behavioural - the real guard idiom through a shell
# ---------------------------------------------------------------------------

GUARD_TEMPLATE = """set +e
timeout {secs}s bash -c '{cmd}'
rc=$?
if [ "$rc" -eq 124 ]; then
  echo "::warning title=demo-timeout::stopped after {secs}s (timeout exit 124)"
elif [ "$rc" -ne 0 ]; then
  echo "::error title=demo::command failed with exit $rc"
  exit "$rc"
fi
echo "after-guard-reached"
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


def test_guard_survives_a_hung_step_and_warns(tmp_path):
    proc = _run_guard(tmp_path, "sleep 10", secs=1)
    assert proc.returncode == 0, (
        f"a hung step still failed the job (rc={proc.returncode}); the guard exists so "
        f"later steps and the commit still run. stderr={proc.stderr!r}"
    )
    assert "::warning" in proc.stdout
    assert "title=demo-timeout" in proc.stdout
    assert "after-guard-reached" in proc.stdout


def test_guard_still_fails_a_real_error(tmp_path):
    proc = _run_guard(tmp_path, "exit 3", secs=5)
    assert proc.returncode == 3, (
        "a genuine crash must still fail; only exit 124 may be downgraded. "
        f"got rc={proc.returncode}"
    )
    assert "::error" in proc.stdout
    assert "after-guard-reached" not in proc.stdout


def test_guard_lets_a_clean_run_through(tmp_path):
    proc = _run_guard(tmp_path, "echo genome-ok", secs=5)
    assert proc.returncode == 0
    assert "genome-ok" in proc.stdout
    assert "::warning" not in proc.stdout
    assert "::error" not in proc.stdout


if __name__ == "__main__":  # pragma: no cover
    sys.exit(pytest.main([__file__, "-v"]))
