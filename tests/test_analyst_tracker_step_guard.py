"""Analyst Tracker: a stuck scrape must not eat the whole job.

Evidence (2026-12-24)
---------------------
`Analyst Tracker  Top 20 Crypto Analysts` (.github/workflows/analyst-tracker.yml) had a
JOB-level `timeout-minutes: 25` and no per-step limit. Run 51507863539 (12-24 04:18Z) is
`cancelled` at 25m15s inside "Run analyst scraper + validation":

  step 3 actions/setup-python   04:18:57 -> 04:29:25   (10m28s, cold pip cache)
  step 7 analyst scraper        04:29:53 -> 04:43:35   (killed by the job cap)
  step 8 Commit results         SKIPPED

GitHub reports a job that reaches its own `timeout-minutes` as **cancelled**, not
`failure`, so the failure digest never fires; and because `Commit results` had no `if:`,
the scraped rows and JSON already written to disk were thrown away. The runs that do
finish take ~20 min, so 25 was barely above a healthy run once the pip cache missed.

What this module enforces
-------------------------
1. Structural: the job cap is >= 45 min; the scraper step declares its own
   `timeout-minutes`; it wraps its command in `timeout Ns`, disarms `bash -e` first,
   and handles the 124 exit code while still failing on any other non-zero exit;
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
WORKFLOW = ROOT / ".github" / "workflows" / "analyst-tracker.yml"

SCRAPER_STEP = "Run analyst scraper + validation"


@pytest.fixture(scope="module")
def job() -> dict:
    wf = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
    return wf["jobs"]["scrape-analysts"]


def _step(job: dict, name: str) -> dict:
    for step in job["steps"]:
        if step.get("name") == name:
            return step
    raise AssertionError(f"step {name!r} is missing from the workflow")


# ---------------------------------------------------------------------------
# Structural
# ---------------------------------------------------------------------------


def test_job_cap_leaves_room_for_a_cold_cache(job):
    cap = job["timeout-minutes"]
    assert cap >= 45, (
        f"job cap is {cap} min; a healthy run is ~20 min and a cold pip cache adds "
        "~10 min to setup-python alone (run 51507863539), so a 25 min cap kills the "
        "scrape mid-step and GitHub reports it as `cancelled`"
    )


def test_scraper_step_has_its_own_wall_clock_cap(job):
    step = _step(job, SCRAPER_STEP)
    assert step.get("timeout-minutes"), (
        f"{SCRAPER_STEP!r} has no step timeout-minutes, so a hung scrape can only be "
        "stopped by the job cap - which cancels the whole run and skips the commit"
    )
    assert step["timeout-minutes"] < job["timeout-minutes"], (
        "the step cap must be smaller than the job cap, otherwise the step never gets "
        "to report a named warning before the job is killed"
    )


def test_scraper_step_wraps_its_command_in_timeout(job):
    run = _step(job, SCRAPER_STEP)["run"]
    first = [ln.strip() for ln in run.splitlines() if ln.strip()][:3]
    assert first[0] == "set +e", (
        "the scraper step must disarm `bash -e` first, or the timeout's non-zero exit "
        f"kills the step before its rc branch can run; got {first[0]!r}"
    )
    assert any(ln.startswith("timeout ") and ln.split()[1].endswith("s") for ln in first), (
        f"the scraper never runs under `timeout Ns`; found {first!r}"
    )


def test_scraper_step_reports_timeout_but_fails_real_errors(job):
    run = _step(job, SCRAPER_STEP)["run"]
    assert "rc=$?" in run, "the scraper step does not capture the command's exit code"
    assert "-eq 124" in run, (
        "the scraper step does not special-case exit 124 (timeout(1)), so a stop would "
        "be indistinguishable from a crash"
    )
    assert "::warning" in run, "the scraper step stops silently on a timeout - no annotation"
    assert 'exit "$rc"' in run, (
        "the scraper step swallows ANY non-zero exit as green; only 124 may be "
        "downgraded to a warning"
    )


def test_commit_runs_even_when_the_scrape_did_not_finish(job):
    commit = _step(job, "Commit results")
    assert str(commit.get("if", "")).replace(" ", "") == "always()", (
        "Commit results must carry `if: always()`; without it a timed-out scrape skips "
        "the commit and every row already written to disk is lost (run 51507863539)"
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
  echo "::error title=demo::scraper exited $rc"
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


def test_guard_survives_a_hung_scrape_and_warns(tmp_path):
    proc = _run_guard(tmp_path, "sleep 10", secs=1)
    assert proc.returncode == 0, (
        f"a hung scrape still failed the step (rc={proc.returncode}); the guard exists so "
        f"the job continues to the commit. stderr={proc.stderr!r}"
    )
    assert "::warning" in proc.stdout
    assert "title=demo-timeout" in proc.stdout


def test_guard_still_fails_a_real_error(tmp_path):
    proc = _run_guard(tmp_path, "exit 3", secs=5)
    assert proc.returncode == 3, (
        "a genuine scraper crash must still fail the step; only exit 124 may be "
        f"downgraded. got rc={proc.returncode}"
    )
    assert "::error" in proc.stdout


def test_guard_lets_a_clean_run_through(tmp_path):
    proc = _run_guard(tmp_path, "echo scrape-ok", secs=5)
    assert proc.returncode == 0
    assert "scrape-ok" in proc.stdout
    assert "::warning" not in proc.stdout
    assert "::error" not in proc.stdout


if __name__ == "__main__":  # pragma: no cover
    sys.exit(pytest.main([__file__, "-v"]))
