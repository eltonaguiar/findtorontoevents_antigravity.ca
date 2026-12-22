"""A `git pull -X ours` must not let a stale local line overwrite a remote fix.

safe_commit_push.sh:290 integrates with
    git pull --no-rebase --no-recurse-submodules -X ours origin <branch>
`-X ours` resolves every conflicting hunk in favour of the current HEAD side.
If this job's line has already committed a STALE copy of a file that another
PR fixed on main, that stale copy is "ours" and the pull keeps it - silently
reverting the fix inside a normal-looking 2-parent merge.

This is the shape of merge 2e2d7bb9913 (2026-12-22T01:31:01Z, committer
github-actions[bot], two parents): result == parent1 for all six workflow files
it touched, and parent1 held the pre-fix content (spike-scanner "transport
failure" x0 vs x2; gha_summary_lib retries=3 vs 6; claude-gainer python-version
'3.11' vs '3.12'). Seven merged fixes were set back by it.

The index-only mode in the same script (SAFE_COMMIT_INDEX_ONLY=1) builds the
commit on origin's tree with only files_to_add replaced, so there is no merge
and no stale base to win. 41 of 59 callers still take the -X ours path.
"""
import os
import subprocess
from pathlib import Path

import pytest

def _git(cwd, *args, env=None):
    e = dict(os.environ, GIT_CONFIG_NOSYSTEM="1", GIT_TERMINAL_PROMPT="0")
    e.update(env or {})
    r = subprocess.run(("git",) + args, cwd=cwd, env=e, capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, f"git {' '.join(args)}: {r.stderr}"
    return r.stdout.strip()


@pytest.fixture()
def env(tmp_path):
    p = tmp_path / "gitconfig"
    p.write_text("[user]\n\temail = t@t\n\tname = t\n[core]\n\tautocrlf = false\n", encoding="utf-8")
    return {"GIT_CONFIG_GLOBAL": str(p)}


def _repo_with_remote_fix(tmp_path, env, local_stale_commit):
    """origin has the fix; the job's line may carry a stale copy of that file."""
    origin = tmp_path / "origin"
    origin.mkdir()
    _git(origin, "init", "-q", "-b", "main", env=env)
    wf = origin / ".github/workflows/w.yml"
    wf.parent.mkdir(parents=True)
    wf.write_text("retries: int = 3\n", encoding="utf-8")
    _git(origin, "add", ".", env=env)
    _git(origin, "commit", "-qm", "seed", env=env)

    job = tmp_path / "job"
    _git(tmp_path, "clone", "-q", "-b", "main", origin.as_uri(), "job", env=env)
    if local_stale_commit:
        # a data job on our line committed its stale checkout copy of the file.
        # It must differ from the seed to be committable - real stale commits
        # differ because main had already moved on; here a trailing marker
        # models "this line's copy is not main's copy".
        (job / ".github/workflows/w.yml").write_text(
            "retries: int = 3\n# stale copy from an earlier checkout\n", encoding="utf-8")
        _git(job, "add", ".github/workflows/w.yml", env=env)
        _git(job, "commit", "-qm", "data refresh (carried stale workflow)", env=env)

    wf.write_text("retries: int = 6\n", encoding="utf-8")
    _git(origin, "add", ".", env=env)
    _git(origin, "commit", "-qm", "fix: retries 3 -> 6", env=env)
    # the job's own data output forces a real integrate
    (job / "data.txt").write_text("v2\n", encoding="utf-8")
    _git(job, "add", "data.txt", env=env)
    _git(job, "commit", "-qm", "bot data", env=env)
    return origin, job


def test_x_ours_pull_reverts_remote_fix_when_local_side_is_stale(tmp_path, env):
    """The defect: this is why the guard exists, and it must stay reproducible."""
    _origin, job = _repo_with_remote_fix(tmp_path, env, local_stale_commit=True)
    _git(job, "pull", "--no-rebase", "--no-recurse-submodules", "-X", "ours", "origin", "main", env=env)

    parents = _git(job, "log", "--format=%p", "-1").split()
    assert len(parents) == 2, "a -X ours pull produces a merge commit (the shape of 2e2d7bb9913)"

    result = (job / ".github/workflows/w.yml").read_text(encoding="utf-8")
    assert "retries: int = 6" not in result, (
        "documented defect: -X ours keeps the stale local copy, reverting the remote fix. "
        "If this now passes it means -X ours stopped taking the stale side - update the guard."
    )


def test_x_ours_pull_keeps_remote_fix_when_local_side_is_clean(tmp_path, env):
    """Control: the revert needs a stale local commit; without one the fix survives."""
    _origin, job = _repo_with_remote_fix(tmp_path, env, local_stale_commit=False)
    _git(job, "pull", "--no-rebase", "--no-recurse-submodules", "-X", "ours", "origin", "main", env=env)
    assert (job / ".github/workflows/w.yml").read_text(encoding="utf-8") == "retries: int = 6\n"


def test_safe_push_prefers_an_ancestor_baseline():
    """The replay baseline must exist AND be an ancestor of HEAD at any fetch depth.

    A baseline that is not an ancestor makes `git diff` describe unrelated
    trees; a baseline that does not exist (HEAD^ on a depth-1 checkout whose
    HEAD is still the shallow boundary) makes the path set empty and drops the
    call into the deletion-only branch.
    """
    src = (Path(__file__).resolve().parents[1] / ".github/scripts/safe_push.sh").read_text(encoding="utf-8")
    assert 'for _cand in "${GITHUB_SHA:-}" "${_OURS}^"; do' in src
    assert "git merge-base --is-ancestor \"$_cand\" \"$_OURS\"" in src
    assert 'git diff --name-only "${_BASE:-$(_OURS)}" "$_OURS"' in src
    # the old baseline may only appear as a FALLBACK candidate, never as the
    # diff's left-hand side
    assert 'git diff --name-only "${_OURS}^"' not in src
