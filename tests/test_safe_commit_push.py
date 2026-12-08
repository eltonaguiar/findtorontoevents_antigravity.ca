"""Exercise the commit helper against disposable local Git remotes only."""

import os
from pathlib import Path
import re
import shutil
import subprocess

import pytest


ROOT = Path(__file__).resolve().parents[1]
HELPER = ROOT / ".github/scripts/safe_commit_push.sh"
GIT = shutil.which("git")


def default_max_retries() -> int:
    """Read the helper's default retry count instead of pinning a magic number.

    #1400 raised the default from 5 to 8. These two tests hard-coded 5, so they
    failed on `main` (8781 passed, 2 failed) and every open PR inherited the red
    gating check. A test that guards the retry path must not itself break when the
    retry count changes: derive it, and keep the assertions about BEHAVIOUR — every
    attempt is made, and exhaustion is a failure.
    """
    match = re.search(
        r"^MAX_RETRIES=\${SAFE_COMMIT_MAX_RETRIES:-(\d+)}", HELPER.read_text(), re.M
    )
    assert match, "MAX_RETRIES default not found in safe_commit_push.sh"
    return int(match.group(1))


def git(repo, *args):
    return subprocess.run(
        [GIT, "-C", str(repo), *args],
        check=True, text=True, capture_output=True, timeout=30,
    ).stdout.strip()


@pytest.fixture
def repositories(tmp_path, monkeypatch):
    monkeypatch.setenv("GIT_CONFIG_COUNT", "0")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    for key in ("TOKEN_FOR_PUSH", "GH_PAT", "GITHUB_REPOSITORY"):
        monkeypatch.delenv(key, raising=False)
    remote = tmp_path / "remote.git"
    seed = tmp_path / "seed"
    git(tmp_path, "init", "--bare", "--initial-branch=main", str(remote))
    git(tmp_path, "clone", remote.as_uri(), str(seed))
    git(seed, "config", "user.name", "Test")
    git(seed, "config", "user.email", "test@example.invalid")
    (seed / "generated.json").write_text('{"value": "base"}\n')
    (seed / "shared.txt").write_text("base\n")
    git(seed, "add", ".")
    git(seed, "commit", "-m", "base")
    git(seed, "push", "origin", "main")
    worker = tmp_path / "worker"
    git(tmp_path, "clone", "--depth=1", remote.as_uri(), str(worker))
    (worker / "generated.json").write_text('{"value": "generated"}\n')
    (worker / "shared.txt").write_text("local unowned edit\n")
    return remote, seed, worker


@pytest.fixture
def runner(tmp_path, monkeypatch):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    wrapper = bin_dir / "git"
    wrapper.write_text(
        """#!/bin/bash
set -eu
printf '%s\\n' "$*" >> "$CALL_LOG"
if [ "$1" = push ]; then
    n=0
    if [ -f "$PUSH_COUNT" ]; then n=$(cat "$PUSH_COUNT"); fi
    n=$((n + 1))
    echo "$n" > "$PUSH_COUNT"
    if [ "$n" -le "${REJECT_COUNT:-0}" ]; then
        printf '%s\\n' "$REJECT_MESSAGE" >&2
        exit 1
    fi
    if [ "${FALSE_SUCCESS:-0}" = 1 ]; then exit 0; fi
fi
exec "$REAL_GIT" "$@"
"""
    )
    wrapper.chmod(0o755)
    sleep = bin_dir / "sleep"
    sleep.write_text("#!/bin/sh\nexit 0\n")
    sleep.chmod(0o755)
    count = tmp_path / "push-count"
    log = tmp_path / "calls"
    monkeypatch.setenv("PATH", str(bin_dir) + os.pathsep + os.environ["PATH"])
    monkeypatch.setenv("REAL_GIT", GIT)
    monkeypatch.setenv("PUSH_COUNT", str(count))
    monkeypatch.setenv("CALL_LOG", str(log))

    def run(worker, message="", rejects=0, false_success=False):
        # Hermetic: a GitHub runner exports GITHUB_REF_NAME=<n>/merge inside the test
        # process, and passing os.environ straight through made the helper target a
        # ref that does not exist ("couldn't find remote ref 1685/merge") on every PR.
        # These tests are about the retry/verify logic, so the ref environment is
        # cleared here and exercised explicitly by the PR-ref tests instead.
        env = {k: v for k, v in os.environ.items()
               if k not in {"GITHUB_REF_NAME", "GITHUB_HEAD_REF", "GITHUB_BASE_REF",
                            "GITHUB_REF", "GITHUB_EVENT_NAME", "SAFE_PUSH_BRANCH"}}
        env.update(REJECT_MESSAGE=message, REJECT_COUNT=str(rejects),
                   FALSE_SUCCESS=str(int(false_success)))
        result = subprocess.run(
            ["bash", str(HELPER), "generated update", "generated.json"],
            cwd=worker, env=env, text=True, capture_output=True, timeout=30,
        )
        return result, int(count.read_text()) if count.exists() else 0, log

    return run


@pytest.mark.parametrize("digits", ["401", "403"])
def test_ref_lock_sha_retries_and_verifies_remote(repositories, runner, digits):
    remote, _, worker = repositories
    result, pushes, calls = runner(
        worker,
        f"remote rejected: cannot lock ref 'refs/heads/main': "
        f"is at abcdef but expected ba7ce14f{digits}f3a92",
        rejects=1,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert pushes == 2
    assert git(remote, "rev-parse", "main") == git(worker, "rev-parse", "HEAD")
    assert "ls-remote origin refs/heads/main" in calls.read_text()
    assert git(remote, "show", "main:generated.json") == '{"value": "generated"}'
    assert git(remote, "show", "main:shared.txt") == "base"
    assert (worker / "shared.txt").read_text() == "local unowned edit\n"


@pytest.mark.parametrize("message", [
    "fatal: HTTP 401", "fatal: HTTP 403", "fatal: Authentication failed",
    "Permission denied", "fatal: could not read Username",
    "remote: invalid credentials", "remote: bad credentials",
])
@pytest.mark.parametrize("rejects", [1, 5])
def test_auth_failure_aborts_without_retry(repositories, runner, message, rejects):
    _, _, worker = repositories
    result, pushes, _ = runner(worker, message, rejects=rejects)
    assert result.returncode != 0
    assert pushes == 1
    assert "Authentication/permission failure" in result.stdout


def test_auth_failure_on_existing_commit_aborts(repositories, runner):
    _, _, worker = repositories
    # First push takes the generic retry path; the second push is a real auth error.
    wrapper = Path(os.environ["PATH"].split(os.pathsep)[0]) / "git"
    wrapper.write_text(wrapper.read_text().replace(
        'printf \'%s\\n\' "$REJECT_MESSAGE" >&2',
        'if [ "$n" -eq 1 ]; then echo "cannot lock ref"; '
        'else echo "fatal: HTTP 401"; fi >&2',
    ))
    result, pushes, _ = runner(worker, rejects=5)
    assert result.returncode != 0
    assert pushes == 2
    assert "Authentication/permission failure" in result.stdout


def test_retry_exhaustion_is_failure(repositories, runner):
    remote, _, worker = repositories
    before = git(remote, "rev-parse", "main")
    limit = default_max_retries()
    # Reject EVERY attempt, so this tests exhaustion rather than "rejects < limit",
    # which is what broke when the default moved from 5 to 8.
    result, pushes, _ = runner(worker, "cannot lock ref: expected f401f", rejects=limit)
    assert result.returncode != 0
    assert pushes == limit, "every attempt must be made before giving up"
    assert f"All {limit} push attempts failed" in result.stdout
    assert git(remote, "rev-parse", "main") == before


def test_successful_repush_must_reach_remote(repositories, runner):
    remote, _, worker = repositories
    before = git(remote, "rev-parse", "main")
    limit = default_max_retries()
    result, pushes, _ = runner(
        worker, "cannot lock ref", rejects=1, false_success=True,
    )
    assert result.returncode != 0, result.stdout
    assert pushes == limit, (
        "a push that reports success without reaching the remote must be retried "
        "until the attempt limit"
    )
    assert git(remote, "rev-parse", "main") == before


def test_shallow_checkout_forty_commits_behind_preserves_changes(repositories, runner):
    remote, seed, worker = repositories
    assert git(worker, "rev-parse", "--is-shallow-repository") == "true"
    for index in range(40):
        (seed / "remote-only.txt").write_text(f"remote update {index}\n")
        git(seed, "add", "remote-only.txt")
        git(seed, "commit", "-m", f"remote update {index}")
    git(seed, "push", "origin", "main")
    result, pushes, _ = runner(worker)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "Rebase failed or timed out" not in result.stdout
    assert pushes == 1
    assert git(remote, "rev-parse", "main") == git(worker, "rev-parse", "HEAD")
    assert git(remote, "show", "main:remote-only.txt") == "remote update 39"
    assert git(remote, "show", "main:generated.json") == '{"value": "generated"}'
    assert git(remote, "show", "main:shared.txt") == "base"
    assert (worker / "shared.txt").read_text() == "local unowned edit\n"


# --- SAFE_COMMIT_INDEX_ONLY: re-parent onto the current tip, never merge ---
#
# copy-trader-intelligence lost every push race because integrating a ~6GB tree
# (240s rebase timeout + ~250s merge) outlasts the gap between main's commits.
# Index-only mode builds the commit directly on the fetched tip instead, so a
# lost race costs one cheap retry. These tests pin that behaviour: no pull, no
# rebase, no merge commit, and origin's copy of unowned files is preserved.


def _index_only(monkeypatch):
    monkeypatch.setenv("SAFE_COMMIT_INDEX_ONLY", "1")
    # The runner stubs sleep, but keep the intent explicit: no jitter.
    monkeypatch.setenv("SAFE_COMMIT_INITIAL_JITTER_MAX", "0")


def test_index_only_mode_reparents_onto_current_tip(repositories, runner, monkeypatch):
    remote, seed, worker = repositories
    _index_only(monkeypatch)
    for index in range(40):
        (seed / "remote-only.txt").write_text(f"remote update {index}\n")
        git(seed, "add", "remote-only.txt")
        git(seed, "commit", "-m", f"remote update {index}")
    git(seed, "push", "origin", "main")
    tip = git(remote, "rev-parse", "main")

    result, pushes, calls = runner(worker)

    assert result.returncode == 0, result.stdout + result.stderr
    assert pushes == 1, "a fresh base on attempt 1 must need exactly one push"
    log = calls.read_text().splitlines()
    assert not [line for line in log if line.startswith(("pull", "rebase", "stash"))], log
    assert "index-only attempt" in result.stdout
    # The fetch must ask for trees+commits only: on the real repo a full fetch
    # exceeds 420s on a hosted runner while a blobless one takes under a second.
    assert [line for line in log if line.startswith("fetch") and "--filter=blob:none" in line], log

    # Our paths win, origin keeps everything else, and no merge commit exists.
    assert git(remote, "show", "main:generated.json") == '{"value": "generated"}'
    assert git(remote, "show", "main:shared.txt") == "base"
    assert git(remote, "show", "main:remote-only.txt") == "remote update 39"
    assert git(remote, "rev-list", "--count", "main") == "42"
    assert git(remote, "rev-parse", "main^") == tip
    # The unowned local edit is reported, not published.
    assert (worker / "shared.txt").read_text() == "local unowned edit\n"


def test_index_only_mode_recovers_from_a_lost_race(repositories, runner, monkeypatch):
    remote, _, worker = repositories
    _index_only(monkeypatch)

    result, pushes, _ = runner(
        worker, "! [rejected] main -> main (fetch first)", rejects=1,
    )

    assert result.returncode == 0, result.stdout + result.stderr
    assert pushes == 2, "the retry must rebuild on a fresh base, not reuse the rejected one"
    assert "lost the race to main" in result.stdout
    assert git(remote, "show", "main:generated.json") == '{"value": "generated"}'


def test_index_only_mode_skips_push_when_contents_already_match(repositories, runner, monkeypatch):
    remote, _, worker = repositories
    _index_only(monkeypatch)
    (worker / "generated.json").write_text('{"value": "base"}\n')

    result, pushes, _ = runner(worker)

    assert result.returncode == 0, result.stdout + result.stderr
    assert pushes == 0
    assert "nothing to push" in result.stdout


def test_index_only_mode_is_off_by_default(repositories, runner):
    _, _, worker = repositories
    result, _, calls = runner(worker)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "Index-only" not in result.stdout
    assert [line for line in calls.read_text().splitlines() if line.startswith("pull")]

def test_pr_ref_is_not_treated_as_a_branch(repositories, runner, tmp_path):
    """A pull_request run has GITHUB_REF_NAME=<n>/merge, which is not a branch.

    Before 2026-12-08 the helper trusted it verbatim, so on every PR it ran
    `git ls-remote origin refs/heads/1685/merge`, failed, burned the whole retry
    budget and reddened CI for branches that changed nothing. A PR must not publish
    onto its base branch, so the helper skips with a notice instead.
    """
    remote, _, worker = repositories
    env = {k: v for k, v in os.environ.items()
           if k not in {"SAFE_PUSH_BRANCH", "GITHUB_BASE_REF", "GITHUB_HEAD_REF"}}
    env.update(GITHUB_REF_NAME="1685/merge", GITHUB_EVENT_NAME="pull_request",
               REJECT_COUNT="0", REJECT_MESSAGE="", FALSE_SUCCESS="0")
    before = git(remote, "rev-parse", "main")
    result = subprocess.run(
        ["bash", str(HELPER), "generated update", "generated.json"],
        cwd=worker, env=env, text=True, capture_output=True, timeout=30,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "pull-request ref" in (result.stdout + result.stderr)
    assert git(remote, "rev-parse", "main") == before, "a PR run must not move the remote"
