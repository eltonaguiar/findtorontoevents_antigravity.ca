"""The Rise of the Claw deploy must FAIL when its scanner data never gets pushed.

`deploy-riseoftheclaw.yml` commits fresh scanner JSON and then pushes it. Until
2026-12-04 that push was wrapped like this:

    for i in 1 2 3; do
      bash .github/scripts/safe_push.sh && break
      echo "Push attempt $i failed, retrying in 10s..."
      sleep 10
    done

`safe_push.sh` already retries internally and exits 1 when it gives up, but the
outer loop ended on a plain `done`: all three failures were swallowed, the step
exited 0, and the Pages deploy below it published STALE data from the previous
run while the workflow reported success. That is the silent-failure signature the
#1389 audit counted 102 of (unfailable steps that look like payload steps).

The step's own script is extracted from the YAML and executed against a throwaway
git repo with a stubbed `safe_push.sh`, so these tests run the real text.
"""
from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest
import yaml

REPO = Path(__file__).resolve().parents[1]
WORKFLOW = REPO / ".github" / "workflows" / "deploy-riseoftheclaw.yml"
STEP = "Commit all scanner data (single atomic push)"


def _commit_step_script() -> str:
    data = yaml.safe_load(WORKFLOW.read_text())
    steps = data["jobs"]["deploy"]["steps"]
    step = next((s for s in steps if s.get("name") == STEP), None)
    assert step is not None, f"step {STEP!r} is gone from the workflow"
    return step["run"]


@pytest.fixture()
def repo_with_stub_push(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    run = lambda *a: subprocess.run(a, cwd=repo, check=True, capture_output=True, text=True)
    run("git", "init", "-q", "-b", "main")
    run("git", "config", "user.email", "t@example.invalid")
    run("git", "config", "user.name", "T")

    (repo / "KIMI_RISEOFTHECLAW" / "data").mkdir(parents=True)
    (repo / "riseoftheclaw" / "data").mkdir(parents=True)
    (repo / "data").mkdir()
    (repo / "KIMI_RISEOFTHECLAW" / "data" / "live_competition.json").write_text('{"v": 1}\n')
    run("git", "add", "-A")
    run("git", "commit", "-q", "-m", "base")

    scripts = repo / ".github" / "scripts"
    scripts.mkdir(parents=True)
    stub = scripts / "safe_push.sh"

    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / "sleep").write_text("#!/bin/sh\nexit 0\n")  # keep retries instant
    (bin_dir / "sleep").chmod(0o755)

    def _run(push_exit: int):
        stub.write_text(f"#!/bin/bash\nexit {push_exit}\n")
        stub.chmod(0o755)
        # Dirty the tracked data file so the script has something to commit.
        (repo / "KIMI_RISEOFTHECLAW" / "data" / "live_competition.json").write_text('{"v": 2}\n')
        env = {**os.environ, "PATH": f"{bin_dir}:{os.environ['PATH']}"}
        return subprocess.run(
            ["bash", "-e", "-c", _commit_step_script()],
            cwd=repo, env=env, capture_output=True, text=True, timeout=120,
        ), repo

    return _run


def test_workflow_parses():
    assert yaml.safe_load(WORKFLOW.read_text())["name"] == "Deploy Rise of the Claw Dashboard"


def test_a_push_that_never_lands_fails_the_step(repo_with_stub_push):
    """The regression: three failed pushes used to end the step with exit 0."""
    proc, repo = repo_with_stub_push(push_exit=1)
    assert proc.returncode != 0, (
        "the step went green even though no push succeeded — the deploy would "
        "publish stale data\n" + proc.stdout + proc.stderr
    )
    assert "::error::" in proc.stdout
    assert "STALE" in proc.stdout
    assert proc.stdout.count("push attempt") == 3, "all three attempts must be reported"


def test_a_successful_push_commits_and_exits_zero(repo_with_stub_push):
    proc, repo = repo_with_stub_push(push_exit=0)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    log = subprocess.run(
        ["git", "log", "-1", "--format=%s"], cwd=repo, capture_output=True, text=True
    ).stdout
    assert "Scanner data update" in log


def test_the_audit_push_swallow_is_annotated_not_silent():
    """The `|| echo ... (non-fatal)` swallow hid a DB write failure with no
    annotation. Kept #1434's `::error::` + `exit 1` so the failure is visible
    (the step fails loud instead of silent-green)."""
    text = WORKFLOW.read_text()
    assert 'audit_push.py 2>&1 || echo "KIMI audit push failed (non-fatal)"' not in text
    assert "::error::audit_push.py failed — DB push did not complete" in text
