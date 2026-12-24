"""Regression guard for the reused-runner artefacts on the db-sync export path (2026-12-24).

Why this file exists
--------------------
Run 51578287291 (2026-12-24 11:53Z) exported nothing: the old
``Verify export script deployed`` step curled the deployed PHP once, got the host's
generic cPanel ``Server error!`` page (HTTP 500), and exited 1 in under a second, so
``Export``/``Upload``/``Import`` were all skipped. That step is gone with the file it
verified: the export now runs on the runner (``tools/db_mirror_export.py``) and needs no
deployed endpoint, so there is nothing left to ping and no retry ladder to preserve.

What survives is the second half of the same run, which is still a live hazard: this is a
self-hosted runner, ``/tmp`` survives between runs, and "Reset reused runner workspace"
only resets ``$GITHUB_WORKSPACE``. The export step was skipped, yet the ``always()``
Summary step read a *previous* run's ``/tmp/db_sync_status.json`` and reported "6/8
exported cleanly", listing that older run's per-database errors - and the Upload step
globs ``/tmp/db_sync/*.b64gz``, so a stale dump can be mirrored as today's data. Both
must therefore be cleared before anything is written.

Invocation: ``python -m pytest tests/test_db_sync_verify_retry.py -v``
"""
from __future__ import annotations

from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
WORKFLOW = REPO_ROOT / ".github" / "workflows" / "db-sync-to-mirror.yml"
EXPORT_STEP = "Export databases from mysql.50webs.com"


def _workflow_text() -> str:
    assert WORKFLOW.exists(), f"missing {WORKFLOW}"
    return WORKFLOW.read_text(encoding="utf-8")


def _step_text(name: str) -> str:
    """The ``run:`` body of one step, located by its ``- name:`` line."""
    text = _workflow_text()
    marker = "      - name: " + name
    start = text.index(marker)
    rest = text[start + len(marker):]
    lines = rest.splitlines(keepends=True)
    body = []
    in_run = False
    for line in lines:
        if line.startswith("      - name:"):
            break
        if line.strip() == "run: |":
            in_run = True
            continue
        if in_run:
            if line.strip() and not line.startswith("          "):
                break
            body.append(line)
    assert body, f"{name}: step has no run body"
    return "".join(body)


def test_export_step_clears_the_previous_runs_artefacts_first():
    """/tmp survives on this reused runner; a skipped export must not leave old state."""
    block = _step_text(EXPORT_STEP)
    mkdir = block.index("mkdir -p /tmp/db_sync")
    assert block.index("rm -rf /tmp/db_sync") < mkdir, (
        "the export step no longer clears /tmp/db_sync before writing: Upload globs "
        "/tmp/db_sync/*.b64gz, so a database that failed today can be mirrored from an "
        "older run's dump"
    )
    assert block.index("rm -f /tmp/db_sync_status.json") < mkdir, (
        "a stale /tmp/db_sync_status.json lets the always() Summary report a previous "
        "run's numbers for a run that exported nothing (run 51578287291 claimed 6/8)"
    )


def test_the_export_step_runs_the_runner_side_export_tool():
    block = _step_text(EXPORT_STEP)
    assert "tools/db_mirror_export.py" in block
    assert "--budget-s" in block, "the step must keep a budget or it can eat the 90-min cap"
    # Credentials arrive as a secret blob, never as substituted PHP.
    import yaml
    doc = yaml.safe_load(_workflow_text())
    step = next(s for job in doc["jobs"].values() for s in job.get("steps", [])
                if s.get("name") == EXPORT_STEP)
    assert step["env"]["DB_CREDENTIALS_JSON"] == "${{ secrets.FINDTORONTOEVENTS_DB_CREDENTIALS }}"


def test_no_step_still_pings_a_deployed_export_script():
    """The whole ping/retry ladder existed to verify a file that is no longer deployed."""
    text = _workflow_text()
    assert "Verify export script deployed" not in text
    assert "db_export_tmp.php?" not in text
    assert "__ping__" not in text
