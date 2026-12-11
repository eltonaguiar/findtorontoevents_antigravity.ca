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
    # GITHUB_REF_NAME/GITHUB_EVENT_NAME leak from the Actions runner into these tests; on a
    # pull_request run they are "<n>/merge" and "pull_request", which made the helper push to
    # a non-existent ref and turned 20 tests red on main. The helper must never infer its
    # target branch from a PR ref, and the tests must not inherit runner state either.
    for key in ("TOKEN_FOR_PUSH", "GH_PAT", "GITHUB_REPOSITORY",
                "GITHUB_REF_NAME", "GITHUB_EVENT_NAME", "GITHUB_REF", "SAFE_PUSH_BRANCH"):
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
# Simulate a server that refuses `--filter=blob:none`, so the helper's full-fetch
# fallback runs. `x=$(cmd)` under `set -e` aborts on cmd's status: a refused fetch
# used to kill the script here instead of falling back and retrying.
# Simulate a ref that does not exist on the remote: `git fetch` answers this with
# rc 128 and "fatal: couldn't find remote ref <branch>", never a recoverable state.
if [ "$1" = fetch ] && [ -n "${FETCH_REJECT_MESSAGE:-}" ]; then
    printf '%s\\n' "$FETCH_REJECT_MESSAGE" >&2
    exit 128
fi
if [ "$1" = fetch ] && printf '%s' "$*" | grep -q -- '--filter=blob:none' && [ "${FAIL_BLOBLESS:-0}" = 1 ]; then
    if [ ! -f "$BLOBLESS_FAILED" ]; then
        : > "$BLOBLESS_FAILED"
        printf '%s\\n' "fatal: filtering not recognized by server" >&2
        exit 1
    fi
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

    def run(worker, message="", rejects=0, false_success=False, **extra_env):
        env = dict(os.environ, REJECT_MESSAGE=message, REJECT_COUNT=str(rejects),
                   FALSE_SUCCESS=str(int(false_success)), **extra_env)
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
    # The rejected attempt's output must be echoed, not swallowed. `x=$(cmd)` under
    # `set -e` aborts on cmd's status, which killed the script at attempt 1 with no
    # log line at all before this was pinned (see #1700 / #1681).
    assert "cannot lock ref" in result.stdout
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


def test_index_only_mode_falls_back_when_blobless_fetch_is_refused(repositories, runner):
    """A refused `--filter=blob:none` fetch must fall back to a full fetch, not abort.

    `_fetch_out=$( _run_capped ... )` is a plain assignment under `set -e`: its exit
    status IS the fetch's, so a rejected blobless fetch used to kill the script before
    the documented full-fetch fallback (and any retry) could run - silently, because
    the captured output was never echoed.
    """
    remote, _, worker = repositories
    failed = worker.parent / "blobless-failed"

    result, pushes, calls = runner(
        worker, FAIL_BLOBLESS="1", BLOBLESS_FAILED=str(failed),
        SAFE_COMMIT_INDEX_ONLY="1", SAFE_COMMIT_INITIAL_JITTER_MAX="0",
    )

    assert result.returncode == 0, result.stdout + result.stderr
    assert pushes == 1
    assert "blobless refused" in result.stdout, result.stdout
    log = [line for line in calls.read_text().splitlines() if line.startswith("fetch")]
    assert [line for line in log if "--filter=blob:none" in line], log
    assert [line for line in log if "--filter=blob:none" not in line], (
        f"the full-fetch fallback must run after the blobless fetch is refused: {log}"
    )
    assert git(remote, "show", "main:generated.json") == '{"value": "generated"}'


def test_index_only_fetch_is_shallow(repositories, runner, monkeypatch):
    """The index-only fetch must ask for the TIP, not the whole history.

    Run 48325909864 (2026-12-09): blobless fetch timed out at 300s, the full
    fallback timed out too, the 900s budget died after two attempts and the board
    stayed frozen at the 14:16 hub although every gate had passed. A depth-1 fetch
    of this repo measured 0.8s from a client, and the shallow tip is all this mode
    needs (its TREE plus the parent commit).
    """
    remote, _, worker = repositories
    _index_only(monkeypatch)

    result, _, calls = runner(worker)
    assert result.returncode == 0, result.stdout + result.stderr
    fetch = [line for line in calls.read_text().splitlines() if line.startswith("fetch")]
    assert fetch, "no fetch call was logged"
    assert any("--depth=1" in line for line in fetch), fetch
    assert "depth=1" in result.stdout, result.stdout
    assert git(remote, "show", "main:generated.json") == '{"value": "generated"}'

    # The knob must actually reach git: two values, two different calls.
    # The git wrapper appends to ONE log for the whole test (CALL_LOG is wired once
    # in the fixture), so without truncating it the second run's fetch list still
    # carries the first run's --depth=1 call and the negative assertion below can
    # never hold. Observed on ci-tests run 48336853557 (attempt 1 and 2): the list
    # contained both '--depth=1 ... origin main' and '--depth=2 ... origin main'.
    calls.write_text("", encoding="utf-8")
    result2, _, calls2 = runner(worker, SAFE_COMMIT_FETCH_DEPTH="2")
    assert result2.returncode == 0, result2.stdout + result2.stderr
    fetch2 = [line for line in calls2.read_text().splitlines() if line.startswith("fetch")]
    assert any("--depth=2" in line for line in fetch2), fetch2
    assert not any("--depth=1" in line for line in fetch2), fetch2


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
    # Default (index-only OFF) integrates via the cheapest working transport: the
    # blobless fetch + local rebase path introduced as the primary strategy, or
    # the legacy full `git pull` fallback. Either proves a real non-index-only
    # integration ran (the index-only path forbids pull/rebase and never emits
    # these), so both are acceptable here.
    calls_txt = calls.read_text()
    assert (
        [line for line in calls_txt.splitlines() if line.startswith("pull")]
        or [line for line in calls_txt.splitlines()
             if line.startswith("fetch") and "--filter=blob:none" in line]
    )


# --- branch targeting: a branch dispatch must not write to main ---
#
# eq-forward-tracker/etf-forward-tracker are dispatched on a PR branch to verify
# a fix. Their commit step must land on the branch it checked out; only the cron
# run on main may write to main. The helper resolves that branch from
# SAFE_PUSH_BRANCH, else GITHUB_REF_NAME (what Actions sets), else main - in both
# the index-only and the legacy pull/push path.


def _branch_worker(remote, seed, worker):
    """Point the shallow worker at a non-main branch that has its own commit."""
    git(seed, "checkout", "-b", "feature")
    (seed / "feature.txt").write_text("feature only\n")
    git(seed, "add", "feature.txt")
    git(seed, "commit", "-m", "feature only")
    git(seed, "push", "origin", "feature")
    (worker / "generated.json").write_text('{"value": "base"}\n')
    git(worker, "fetch", "--depth=1", "origin", "feature")
    git(worker, "checkout", "-B", "feature", "FETCH_HEAD")
    (worker / "generated.json").write_text('{"value": "generated"}\n')
    return git(remote, "rev-parse", "refs/heads/main")


def test_index_only_push_branch_writes_only_that_branch(repositories, runner, monkeypatch):
    remote, seed, worker = repositories
    _index_only(monkeypatch)
    main_before = _branch_worker(remote, seed, worker)
    feature_before = git(remote, "rev-parse", "refs/heads/feature")

    # Only a workflow_dispatch run inherits the branch it was started from, so the
    # event name is part of the contract (a pull_request run must not target "<n>/merge").
    result, pushes, calls = runner(
        worker, GITHUB_EVENT_NAME="workflow_dispatch", GITHUB_REF_NAME="feature",
    )

    assert result.returncode == 0, result.stdout + result.stderr
    assert pushes == 1
    assert "origin/feature" in result.stdout
    assert git(remote, "rev-parse", "refs/heads/feature^") == feature_before
    assert git(remote, "show", "feature:generated.json") == '{"value": "generated"}'
    assert git(remote, "show", "feature:feature.txt") == "feature only"
    # main must be untouched by a branch run
    assert git(remote, "rev-parse", "refs/heads/main") == main_before
    log = calls.read_text().splitlines()
    assert any(line.startswith("fetch") and "feature" in line for line in log), log


def test_legacy_push_branch_writes_only_that_branch(repositories, runner):
    remote, seed, worker = repositories
    main_before = _branch_worker(remote, seed, worker)
    feature_before = git(remote, "rev-parse", "refs/heads/feature")

    result, pushes, _ = runner(worker, SAFE_PUSH_BRANCH="feature")

    assert result.returncode == 0, result.stdout + result.stderr
    assert pushes == 1
    assert git(remote, "rev-parse", "refs/heads/feature^") == feature_before
    assert git(remote, "show", "feature:generated.json") == '{"value": "generated"}'
    assert git(remote, "rev-parse", "refs/heads/main") == main_before


def test_pull_request_event_does_not_target_the_merge_ref(repositories, runner, monkeypatch):
    """On a pull_request run GITHUB_REF_NAME is "<n>/merge", which is not a branch.

    The helper must not derive its target from it: CI Tests showed every index-only
    attempt logging "fetch of origin/1681/merge failed rc=128". Only a
    workflow_dispatch run inherits its branch; everything else targets main.
    """
    remote, seed, worker = repositories
    _index_only(monkeypatch)
    main_before = _branch_worker(remote, seed, worker)
    feature_before = git(remote, "rev-parse", "refs/heads/feature")

    result, pushes, _ = runner(
        worker, GITHUB_EVENT_NAME="pull_request", GITHUB_REF_NAME="1681/merge",
    )

    assert result.returncode == 0, result.stdout + result.stderr
    assert pushes == 1
    assert "1681/merge" not in result.stdout
    assert git(remote, "show", "main:generated.json") == '{"value": "generated"}'
    assert git(remote, "rev-parse", "refs/heads/feature") == feature_before
    assert git(remote, "rev-parse", "refs/heads/main") != main_before


# --- a target ref that does not exist must not consume the budget ---------
# strategy-exploration run 48309938625 (2026-12-09) was dispatched from PR #1790's
# branch; the branch was deleted when the PR merged mid-run, so all 8 index-only
# attempts died on `fatal: couldn't find remote ref` and 186 s of the 900 s budget
# was spent re-asking a question the remote had already answered.


def test_missing_target_branch_aborts_before_any_attempt(repositories, runner, monkeypatch):
    remote, _, worker = repositories
    _index_only(monkeypatch)
    main_before = git(remote, "rev-parse", "main")

    result, pushes, _ = runner(
        worker, GITHUB_EVENT_NAME="workflow_dispatch", GITHUB_REF_NAME="deleted-branch",
    )

    assert result.returncode != 0
    assert pushes == 0, "a ref that cannot exist must not be pushed to at all"
    assert "has no branch 'deleted-branch'" in result.stdout
    assert "Index-only push attempt" not in result.stdout, result.stdout
    assert "non-retryable" in result.stdout
    assert git(remote, "rev-parse", "main") == main_before


def test_deleted_target_ref_stops_after_one_attempt(repositories, runner, monkeypatch):
    """rc=128 "couldn't find remote ref" is final, not a lost race to back off from."""
    remote, _, worker = repositories
    _index_only(monkeypatch)
    main_before = git(remote, "rev-parse", "main")

    result, pushes, _ = runner(
        worker, FETCH_REJECT_MESSAGE="fatal: couldn't find remote ref main",
    )

    assert result.returncode != 0
    assert pushes == 0
    assert result.stdout.count("Index-only push attempt") == 1, (
        "the helper must not retry a ref the remote says does not exist"
    )
    assert "non-retryable" in result.stdout
    assert "All " not in result.stdout
    assert git(remote, "rev-parse", "main") == main_before
