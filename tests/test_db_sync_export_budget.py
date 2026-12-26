"""Time-budget guard for the db-sync-to-mirror export path (2026-12-24).

Why this file exists
--------------------
Runs 252 (2026-12-23) and 253 (2026-12-24) were both killed at exactly ``45m0s`` inside
"Export databases from findtorontoevents.ca". Upload and Import were skipped, so nothing
was mirrored for two days - and because a job that hits its own ``timeout-minutes`` is
recorded as ``cancelled`` rather than ``failure``, no alert ever fired.

The old step (a ``<<'PYEOF'`` block that fetched tables over HTTP from a deployed PHP
file) is gone: the export now runs on the runner as ``tools/db_mirror_export.py``, which
removes the ping/retry ladder, the per-table HTTP timeout, the 500-wave handling and the
whole-database-payload decoding along with it. Their tests went with them, because the
code they executed no longer exists.

Two properties still decide whether this job can finish inside its cap, and both are
pinned here as workflow text (the tool's own behaviour is covered by
``tests/test_db_mirror_export.py``):

* the job timeout leaves room for a full budgeted export plus upload and import;
* python is unbuffered, so a slow step is readable while it runs.
"""
from __future__ import annotations

import re
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
WORKFLOW = REPO_ROOT / ".github" / "workflows" / "db-sync-to-mirror.yml"
EXPORT_STEP = "Export databases from mysql.50webs.com"


def _workflow_text() -> str:
    assert WORKFLOW.exists(), f"missing {WORKFLOW}"
    return WORKFLOW.read_text(encoding="utf-8")


def _step(name: str) -> dict:
    doc = yaml.safe_load(_workflow_text())
    for job in doc["jobs"].values():
        for step in job.get("steps", []):
            if step.get("name") == name:
                return step
    raise AssertionError(f"{name!r} is missing from {WORKFLOW.name}")


def test_job_timeout_leaves_room_for_the_whole_sync():
    """45 minutes was the cap that killed runs 252 and 253 mid-export."""
    doc = yaml.safe_load(_workflow_text())
    timeouts = [job.get("timeout-minutes") for job in doc["jobs"].values()]
    assert timeouts and all(timeouts), "the job no longer declares timeout-minutes"
    assert max(timeouts) >= 90, (
        f"job timeout is {max(timeouts)}m; two runs died at 45m inside the export step, "
        "which skips Upload and Import and is recorded as `cancelled`, not `failure`"
    )


def test_the_export_step_caps_itself_below_the_job_cap():
    """A self-imposed budget is what stops the step from eating the job cap again."""
    run = _step(EXPORT_STEP)["run"]
    match = re.search(r"--budget-s\s+(\d+)", run)
    assert match, f"{EXPORT_STEP} must pass --budget-s: {run!r}"
    budget_s = int(match.group(1))
    assert 1800 <= budget_s <= 3600, (
        f"budget {budget_s}s must leave room for upload + import inside the 90-minute job"
    )


def test_the_export_no_longer_runs_from_a_deployed_php_file():
    """The PHP export ran in the 50webs docroot with the whole credential map beside it."""
    run = _step(EXPORT_STEP)["run"]
    assert "PYEOF" not in run, "the export step still embeds its own python block"
    assert "urllib" not in run, "the export still fetches tables over HTTP"
    assert "tools/db_mirror_export.py" in run


def test_export_python_is_unbuffered():
    """A complete 8-DB export emits ~1.4 KB, under python's 8 KB block buffer.

    Without PYTHONUNBUFFERED the log of a healthy run is empty until exit, so the 45
    silent minutes of runs 252/253 could not be read as slow-or-hung.
    """
    head = _workflow_text().split("steps:")[0]  # job-level env, before any step
    assert re.search(r"^\s+PYTHONUNBUFFERED:\s*[\"']?1[\"']?\s*$", head, re.M), (
        "python3 stdout stays block-buffered: a successful export prints nothing"
    )


def test_the_export_step_never_receives_the_database_password_as_a_flag():
    """An argv-visible credential ends up in the process table and the run log."""
    step = _step(EXPORT_STEP)
    assert set(step.get("env") or {}) == {"DB_CREDENTIALS_JSON"}
    run = step["run"]
    assert "--user" not in run and "--password" not in run

def test_the_export_step_refuses_to_mirror_a_partial_export():
    """The export exits 0 when only ONE database was written, so a partial set was
    uploaded and imported. Run 51744465525 (07:05Z) exported *_stocks with 306 failed
    tables ("MySQL Connection not available") and run 51754598012 imported 6 of 7; the
    always() Summary only reported it after the mirror had been rewritten.
    """
    run = _step(EXPORT_STEP)["run"]
    assert "db_sync_status.json" in run, (
        "the export step must read the status file it just wrote before uploading"
    )
    guard = run.split("db_mirror_export.py", 1)[1]
    assert "sys.exit(1)" in guard and "exported" in guard and "total" in guard, (
        "a partial export (errors, or exported < total) must fail the step before Upload"
    )
