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

Three properties still decide what this job reports, and all are pinned here: the first
two as workflow text (the tool's own behaviour is covered by
``tests/test_db_mirror_export.py``), the third by running the Summary step's own program.

* the job timeout leaves room for a full budgeted export plus upload and import;
* python is unbuffered, so a slow step is readable while it runs;
* the Summary headline counts tables declined over the per-table size cap, so it cannot
  print "N/8 exported cleanly" for a database whose biggest table was never mirrored.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
import textwrap
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
WORKFLOW = REPO_ROOT / ".github" / "workflows" / "db-sync-to-mirror.yml"
EXPORT_STEP = "Export databases from mysql.50webs.com"
SUMMARY_STEP = "Summary"
STATUS_PATH = "/tmp/db_sync_status.json"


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


def _summary_program(status_file: Path) -> str:
    """The Summary step's real python block, pointed at ``status_file`` instead of /tmp.

    The block is executed, not grepped: a headline is what a consumer reads, and only
    running the step shows which text it prints for a given status.
    """
    run = _step(SUMMARY_STEP)["run"]
    match = re.search(r"python3 - <<'PYEOF2'\r?\n(.*?)\r?\n\s*PYEOF2", run, re.S)
    assert match, f"{SUMMARY_STEP} no longer embeds a python3 <<'PYEOF2' block"
    program = textwrap.dedent(match.group(1))
    target = status_file.as_posix()
    program = program.replace(f"pathlib.Path('{STATUS_PATH}')",
                              "pathlib.Path(%r)" % target)
    assert target in program, "the status path is no longer one literal"
    return program


def _run_summary(tmp_path: Path, status: dict) -> subprocess.CompletedProcess:
    status_file = tmp_path / "db_sync_status.json"
    status_file.write_text(json.dumps(status), encoding="utf-8")
    return subprocess.run([sys.executable, "-c", _summary_program(status_file)],
                          capture_output=True, text=True)


def test_summary_headline_counts_a_declined_table_and_never_says_cleanly(tmp_path):
    """Stocks' biggest table is over the cap; the database still counts as exported."""
    done = _run_summary(tmp_path, {
        "exported": 8, "total": 8,
        "declined": 1, "declined_tables": ["ejaguiar1_stocks.bt_backtest_trades"],
        "errors": [], "notes": ["ejaguiar1_stocks.bt_backtest_trades: 29800.0 MB over the 256 MB per-table cap"],
    })
    out = done.stdout
    assert done.returncode == 0, out + done.stderr
    assert "8/8 exported, 1 table(s) declined by size" in out, out
    assert "exported cleanly" not in out, out
    assert "db-sync clean:" not in out, out
    assert "::warning title=db-sync declined::" in out and "bt_backtest_trades" in out, out


def test_summary_headline_still_says_cleanly_when_no_table_was_declined(tmp_path):
    """No ``declined`` key at all: a status file from before this field existed."""
    done = _run_summary(tmp_path, {"exported": 8, "total": 8, "errors": [], "notes": []})
    out = done.stdout
    assert done.returncode == 0, out + done.stderr
    assert "| **Databases** | 8/8 exported cleanly |" in out, out
    assert "db-sync clean: 8/8 databases" in out, out


def test_summary_still_fails_a_partial_export_that_also_declined_a_table(tmp_path):
    done = _run_summary(tmp_path, {
        "exported": 7, "total": 8, "declined": 1, "declined_tables": ["a.b"],
        "errors": ["c: no credentials in DB_CREDENTIALS_JSON"], "notes": [],
    })
    out = done.stdout
    assert done.returncode == 1, out + done.stderr
    assert "::error::db-sync: 7/8 databases exported cleanly; a partial sync is a failure" in out, out
    assert "7/8 exported, 1 table(s) declined by size" in out, out
