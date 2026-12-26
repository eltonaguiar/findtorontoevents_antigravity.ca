"""The post-merge gate must repair a hybridised generated payload, not fail the run.

`git pull -X ours` resolves hunk by hunk, so when this run's freshly generated
`audit_dashboard/data/anti_overfit_audit.json` and main's copy both carry a row
for the same strategy at non-overlapping positions, BOTH rows survive with
different metrics. `tools/apply_dsr_probation_labels.py --apply` then refuses
(exit 3: "appears twice with different metrics -- not a duplicate"), which is
what failed audit-dashboard's "Commit updated data" step on 2026-12-09 at
08:18Z (`claude_ml_moderate_mut`) and 11:39Z (`ensemble`).

audit-dashboard is that file's only producer, so the pre-merge copy this run
generated is authoritative. The hook restores it and re-stamps, which keeps the
push (and every downstream step) alive; a payload that even the pre-merge copy
cannot verify must still refuse.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
HOOK = ROOT / ".github" / "scripts" / "audit_dashboard_post_merge.sh"
LABELLER = ROOT / "tools" / "apply_dsr_probation_labels.py"
GIT = shutil.which("git")
BASH = shutil.which("bash")

pytestmark = pytest.mark.skipif(
    not (GIT and BASH and HOOK.exists() and LABELLER.exists()),
    reason="git, bash and the post-merge hook are required",
)

PAYLOAD = Path("audit_dashboard/data/anti_overfit_audit.json")


def _payload(rows):
    return {
        "generated_at": "2026-12-09T08:00:00Z",
        "n_strategies_audited": len(rows),
        "strategies": rows,
    }


CLEAN = _payload([
    {"strategy": "ensemble", "n": 66, "pf": 0.86, "dsr": 0.0015},
])
# The merge kept main's copy of the row *and* ours: same key, different metrics.
HYBRID = _payload([
    {"strategy": "ensemble", "n": 66, "pf": 0.86, "dsr": 0.0015},
    {"strategy": "ensemble", "n": 70, "pf": 1.20, "dsr": 0.30},
])

# The same hybrid, but the two sides carry DIFFERENT strategies, so no key is
# duplicated: the only symptom is the declared count disagreeing with the rows
# (`--check` exit 1, not the labeller's exit 3). Measured on audit-dashboard
# run 51895556342 (2026-12-26T06:22Z): "n_strategies_audited=103 but the payload
# has 105 rows".
COUNT_HYBRID = _payload([
    {"strategy": "ensemble", "n": 66, "pf": 0.86, "dsr": 0.0015},
    {"strategy": "momentum_squeeze", "n": 41, "pf": 1.10, "dsr": 0.20},
])
COUNT_HYBRID["n_strategies_audited"] = 1


def _run(cwd, *args):
    return subprocess.run(
        [*args], cwd=str(cwd), text=True, capture_output=True, timeout=120
    )


def _git(cwd, *args):
    result = _run(cwd, GIT, *args)
    if result.returncode != 0:
        raise AssertionError(
            f"git {' '.join(args)} failed\n{result.stdout}\n{result.stderr}"
        )
    return result.stdout


@pytest.fixture()
def hybrid_repo(tmp_path):
    """A repo whose HEAD is a merge commit carrying the hybridised payload.

    Layout mirrors what the workflow sees: the real labeller under
    ``tools/``, the real hook under ``.github/scripts/``, and no-ops for the
    downstream gates that need the full checkout.
    """
    return _hybrid_repo(tmp_path, HYBRID)


@pytest.fixture()
def count_hybrid_repo(tmp_path):
    """A merge commit whose payload has a stale declared count (no duplicate key)."""
    return _hybrid_repo(tmp_path, COUNT_HYBRID)


def _hybrid_repo(tmp_path, hybrid, pre_merge_payload=None):
    """``pre_merge_payload`` overrides what this run had generated before the
    merge; the default is the clean payload that the repair restores."""
    repo = tmp_path / "repo"
    (repo / "tools").mkdir(parents=True)
    (repo / ".github" / "scripts").mkdir(parents=True)
    (repo / PAYLOAD).parent.mkdir(parents=True)
    shutil.copy2(LABELLER, repo / "tools" / LABELLER.name)
    shutil.copy2(HOOK, repo / ".github" / "scripts" / HOOK.name)
    # Gates that are not the subject of this test.
    (repo / "tools" / "detect_merge_hybrid.py").write_text(
        "import sys\nsys.exit(0)\n", encoding="utf-8")
    (repo / ".github" / "scripts" / "verify_dashboard_publish_consistency.py").write_text(
        "import sys\nsys.exit(0)\n", encoding="utf-8")

    _git(repo, "init", "-q", "-b", "main")
    _git(repo, "config", "user.email", "test@example.com")
    _git(repo, "config", "user.name", "test")

    (repo / PAYLOAD).write_text(json.dumps(CLEAN, indent=2), encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "base")

    # The commit this attempt started from: this run's freshly generated payload
    # (same row, newer timestamp -- a regeneration, not a no-op commit).
    fresh = pre_merge_payload or dict(CLEAN, generated_at="2026-12-09T09:00:00Z")
    (repo / PAYLOAD).write_text(json.dumps(fresh, indent=2), encoding="utf-8")
    _git(repo, "commit", "-q", "-am", "chore: regenerate payload")
    pre_merge = _git(repo, "rev-parse", "HEAD").strip()

    # The line-based merge that hybridised the file.
    (repo / PAYLOAD).write_text(json.dumps(hybrid, indent=2), encoding="utf-8")
    _git(repo, "commit", "-q", "-am", "merge origin/main")
    return repo, pre_merge


def test_hybridised_payload_is_restored_from_the_pre_merge_commit(hybrid_repo):
    repo, pre_merge = hybrid_repo

    result = subprocess.run(
        [BASH, str(repo / ".github/scripts" / HOOK.name), "1"],
        cwd=str(repo), text=True, capture_output=True, timeout=120,
        env={**os.environ, "PUSH_PRE_MERGE_HEAD": pre_merge},
    )

    assert result.returncode == 0, result.stdout + result.stderr
    assert "restoring the pre-merge payload" in result.stdout

    rows = json.loads((repo / PAYLOAD).read_text(encoding="utf-8"))["strategies"]
    assert len(rows) == 1, f"hybrid survived: {rows}"
    assert rows[0]["n"] == 66, "restored the wrong side of the merge"
    assert rows[0]["publication_label"], "labels were not re-stamped"

    # The repair must become a commit, or the hybrid stays in the merge commit.
    log = _git(repo, "log", "--oneline", "-1")
    assert "re-stamp publication labels" in log


def test_hybrid_payload_still_refuses_without_a_pre_merge_commit(hybrid_repo):
    repo, _ = hybrid_repo

    result = _run(repo, BASH, str(repo / ".github/scripts" / HOOK.name), "1")

    assert result.returncode == 3, result.stdout + result.stderr
    assert "REFUSING" in result.stderr


def test_count_mismatch_is_also_restored_from_the_pre_merge_commit(count_hybrid_repo):
    """`--check` exit 1 (declared count != rows) is the same hybrid as exit 3."""
    repo, pre_merge = count_hybrid_repo

    result = subprocess.run(
        [BASH, str(repo / ".github/scripts" / HOOK.name), "1"],
        cwd=str(repo), text=True, capture_output=True, timeout=120,
        env={**os.environ, "PUSH_PRE_MERGE_HEAD": pre_merge},
    )

    assert result.returncode == 0, result.stdout + result.stderr
    assert "restoring the pre-merge payload" in result.stdout

    payload = json.loads((repo / PAYLOAD).read_text(encoding="utf-8"))
    assert len(payload["strategies"]) == 1, f"hybrid survived: {payload['strategies']}"
    assert payload["n_strategies_audited"] == 1
    log = _git(repo, "log", "--oneline", "-1")
    assert "re-stamp publication labels" in log


def test_count_mismatch_still_refuses_without_a_pre_merge_commit(count_hybrid_repo):
    repo, _ = count_hybrid_repo

    result = _run(repo, BASH, str(repo / ".github/scripts" / HOOK.name), "1")

    assert result.returncode != 0, result.stdout + result.stderr


def test_count_mismatch_refuses_when_the_pre_merge_copy_also_fails(tmp_path):
    """Restoring is only safe if the restored copy passes `--check` itself.

    Without the post-restore `--check` in the hook, a pre-merge payload that is
    itself inconsistent is re-stamped, declared repaired (rc forced to 0) and
    pushed -- exactly the payload the gate exists to reject.
    """
    repo, pre_merge = _hybrid_repo(
        tmp_path, COUNT_HYBRID,
        # The count disagrees with the rows before any merge happened (a
        # different timestamp keeps the merge commit a real change).
        pre_merge_payload=dict(COUNT_HYBRID, generated_at="2026-12-09T09:00:00Z"),
    )

    result = subprocess.run(
        [BASH, str(repo / ".github/scripts" / HOOK.name), "1"],
        cwd=str(repo), text=True, capture_output=True, timeout=120,
        env={**os.environ, "PUSH_PRE_MERGE_HEAD": pre_merge},
    )

    assert result.returncode == 3, result.stdout + result.stderr
    assert "the pre-merge payload also fails the label gate" in result.stdout
    log = _git(repo, "log", "--oneline", "-1")
    assert "re-stamp publication labels" not in log, "an unverifiable payload was committed"
