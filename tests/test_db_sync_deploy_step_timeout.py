"""Bound guard for ``.github/workflows/db-sync-to-mirror.yml`` step 7 and its cleanup.

Why this file exists
--------------------
Runs 51660544445 (2026-12-24 20:21:09-20:59:21Z) and 51662400648 (20:34:38-20:59:22Z,
cancelled) both printed ``Import runner prepared`` from the step "Deploy import runner
to torontoevent.net" and then produced nothing for 38 minutes until the runner killed
them. That step declared no ``timeout-minutes``, so the only bound on it was the job's
90-minute cap - and when the job cap fires it terminates every remaining step, so
"Clean up temp scripts from both servers" was killed too and the temp runners stayed on
both FTP servers.

These tests pin the two decisions that live in this workflow alone:

* step 7 declares its own ``timeout-minutes``, sized from its healthy wall time and
  strictly under the job cap, and
* the cleanup step keeps ``if: always()`` so a failed deploy still reaches it.

The lftp ``net:timeout`` / ``net:max-retries`` bounds and the export budget are owned
by PRs #2706 / #2719 and are deliberately not pinned here.

Invocation: ``python -m pytest tests/test_db_sync_lftp_net_bounds.py -v``
"""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
WORKFLOW = REPO_ROOT / ".github" / "workflows" / "db-sync-to-mirror.yml"

HANGING_STEP = "Deploy import runner to torontoevent.net"
CLEANUP_STEP = "Clean up temp scripts from both servers"


@pytest.fixture(scope="module")
def workflow() -> dict:
    assert WORKFLOW.exists(), f"missing {WORKFLOW}"
    return yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))


def _sync_job(workflow: dict) -> dict:
    jobs = workflow["jobs"]
    assert len(jobs) == 1, f"expected the single sync job, found {sorted(jobs)}"
    return next(iter(jobs.values()))


def _step(workflow: dict, name: str) -> dict:
    for step in _sync_job(workflow).get("steps") or []:
        if step.get("name") == name:
            return step
    raise AssertionError(f"step {name!r} is missing from {WORKFLOW.name}")


def test_the_step_that_hung_has_its_own_timeout(workflow: dict) -> None:
    """The job's 90-minute cap was the only bound, and it killed the cleanup with it."""
    step = _step(workflow, HANGING_STEP)
    assert "timeout-minutes" in step, (
        f"{HANGING_STEP!r} declares no timeout-minutes: the job cap decides when it "
        "ends, and that terminates the always() cleanup too (runs 51660544445 and "
        "51662400648)"
    )
    step_timeout = step["timeout-minutes"]
    job_timeout = _sync_job(workflow)["timeout-minutes"]
    # A healthy deploy of this runner takes a couple of minutes; 10 fails fast on a
    # stalled FTP read without pinching a slow runner.
    assert step_timeout <= 10, (
        f"{HANGING_STEP!r} timeout is {step_timeout}m; the healthy wall time is a "
        "couple of minutes, so a cap above 10m is not a fail-fast bound"
    )
    assert step_timeout < job_timeout, (
        f"step timeout {step_timeout}m is not under the job's {job_timeout}m, so the "
        "job cap still decides when this step ends"
    )


def test_cleanup_runs_even_after_a_failed_or_terminated_deploy(workflow: dict) -> None:
    """Runs 51660544445 / 51662400648 left the temp runners on both FTP servers."""
    step = _step(workflow, CLEANUP_STEP)
    condition = str(step.get("if", "")).replace(" ", "")
    assert condition in {"always()", "${{always()}}"}, (
        f"{CLEANUP_STEP!r} must carry `if: always()` so a failed deploy still cleans "
        f"up (found: {step.get('if')!r})"
    )
