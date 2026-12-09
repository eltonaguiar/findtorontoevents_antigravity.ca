"""The forward trackers must never commit through an uncapped git call again.

Run 48168566690 (eq-forward-tracker, branch dispatch during #1635 verification)
passed its replay gate, committed at 21:45:15Z, and then produced no output for 24
minutes: `git pull --rebase --autostash origin main` in a `fetch-depth: 1` clone had
to deepen the shallow clone back to a merge base, which on this repo means pulling
hours of rewritten multi-MB hub snapshots (5.94 GiB pack, ~2,500 commits/day). The
job's `timeout-minutes: 25` was the only bound, so the run recorded `cancelled`
instead of the green gate result it had actually produced.

These assertions pin the replacement: the commit goes through the index-only helper
(blobless fetch, no rebase of the working tree), every network call is capped, and
the step itself is capped. The push target is the helper's job: it resolves
GITHUB_REF_NAME, so a PR-branch dispatch commits to that branch and only the cron
run writes to main.
"""

from pathlib import Path

import pytest
import yaml


ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS = [
    ROOT / ".github/workflows/eq-forward-tracker.yml",
    ROOT / ".github/workflows/etf-forward-tracker.yml",
]
STEP_NAME = "Commit state + observations when materially changed"


def _commit_step(path):
    doc = yaml.safe_load(path.read_text(encoding="utf-8"))
    steps = doc["jobs"]["track"]["steps"]
    for step in steps:
        if step.get("name") == STEP_NAME:
            return step
    raise AssertionError(f"{path.name} has no step named {STEP_NAME!r}")


@pytest.mark.parametrize("path", WORKFLOWS, ids=lambda p: p.name)
def test_commit_step_is_index_only_and_capped(path):
    step = _commit_step(path)
    env = step.get("env", {})

    assert env.get("SAFE_COMMIT_INDEX_ONLY") == "1", (
        "the commit step must use index-only mode: a `git pull --rebase` in this "
        "fetch-depth:1 clone unshallows the whole blob history (run 48168566690)"
    )
    assert "GIT_NET_TIMEOUT" in env and "MAX_TOTAL_SECONDS" in env, (
        "each git call and the whole step need explicit caps"
    )
    # A hang has to fail this step named, in ~2 minutes, not eat the job budget.
    assert step.get("timeout-minutes", 10**6) <= 5
    assert "safe_commit_push.sh" in step["run"]


@pytest.mark.parametrize("path", WORKFLOWS, ids=lambda p: p.name)
def test_commit_step_has_no_unbounded_git_transport_call(path):
    step = _commit_step(path)
    offending = []
    for line in step["run"].splitlines():
        stripped = line.strip()
        if stripped.startswith("#"):
            continue
        first = stripped.split()[0] if stripped else ""
        # The helper owns every network call; the step body must not run one itself.
        if first in ("git", "if", "for", "while") and " git " in f" {stripped} ":
            parts = stripped.replace("if ", "").replace("!", "").split()
            if len(parts) > 1 and parts[0] == "git" and parts[1] in (
                "pull", "push", "fetch", "rebase", "merge", "stash",
            ):
                offending.append(stripped)
    assert not offending, (
        "commit step calls git transport directly instead of safe_commit_push.sh: "
        f"{offending}"
    )
