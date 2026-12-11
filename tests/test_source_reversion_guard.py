"""The source-reversion guard must never let a stale branch revert a protected source file.

Measured failure it prevents (2026-12-09): the merges that reverted the hub also
reverted tools/strategy_hub.py to a copy predating the instrument-coverage split, so
two regenerated hubs published without unknown_row_declared / unknown_row_undeclared
while every workflow reported success.
"""

import os
from pathlib import Path
import shutil
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]
GUARD = ROOT / "tools" / "source_reversion_guard.py"

# This host's PATH resolves `git` to a blocked MSYS binary; a Windows checkout has
# the real one here. CI keeps shutil.which.
_CANDIDATE = r"C:\Program Files\Git\cmd\git.exe"
GIT = _CANDIDATE if os.path.exists(_CANDIDATE) else shutil.which("git")

PATH = "tools/strategy_hub.py"
OTHER = "tools/cost_basis.py"
OLD = 'SPLIT = False\n'
NEW = 'SPLIT = True\n'


def git(repo, *args):
    return subprocess.run(
        [GIT, "-C", str(repo), *args],
        check=True, text=True, capture_output=True, timeout=60,
    ).stdout.strip()


def write(repo, rel, text):
    path = Path(repo) / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def run_guard(repo, paths_file, *extra):
    env = dict(os.environ)
    env["GIT_BIN"] = GIT
    return subprocess.run(
        [
            sys.executable, str(GUARD), "--repo", str(repo),
            "--ref", "origin/main", "--paths-file", str(paths_file), *extra,
        ],
        capture_output=True, text=True, timeout=120, env=env,
    )


def seed(tmp_path, paths_file, source=OLD):
    """origin/main carries `source`; the worker clone starts from it."""
    os.environ.setdefault("GIT_CONFIG_GLOBAL", os.devnull)
    os.environ.setdefault("GIT_CONFIG_NOSYSTEM", "1")
    remote = tmp_path / "remote.git"
    seed_repo = tmp_path / "seed"
    git(tmp_path, "init", "--bare", "--initial-branch=main", str(remote))
    git(tmp_path, "clone", remote.as_uri(), str(seed_repo))
    git(seed_repo, "config", "user.name", "Test")
    git(seed_repo, "config", "user.email", "test@example.invalid")
    write(seed_repo, PATH, source)
    write(seed_repo, OTHER, OLD)
    paths_file.write_text(PATH + "\n" + OTHER + "\n", encoding="utf-8")
    git(seed_repo, "add", ".")
    git(seed_repo, "commit", "-m", "remote source")
    git(seed_repo, "push", "origin", "main")

    worker = tmp_path / "worker"
    git(tmp_path, "clone", remote.as_uri(), str(worker))
    git(worker, "config", "user.name", "Test")
    git(worker, "config", "user.email", "test@example.invalid")
    return worker, seed_repo


def advance_remote(seed_repo, worker):
    """origin/main moves the protected source forward; the worker must see it.

    The guard never touches the network - the caller fetches before pushing, exactly
    as safe_push.sh/safe_commit_push.sh do - so the fixture fetches here.
    """
    write(seed_repo, PATH, NEW)
    git(seed_repo, "add", ".")
    git(seed_repo, "commit", "-m", "remote split")
    git(seed_repo, "push", "origin", "main")
    git(worker, "fetch", "--quiet", "origin")


def test_untouched_source_that_remote_advanced_is_restored_and_amended(tmp_path):
    paths_file = tmp_path / "paths.txt"
    worker, seed_repo = seed(tmp_path, paths_file)
    advance_remote(seed_repo, worker)
    # The worker commits an unrelated data change on its stale checkout.
    write(worker, "docs/data.json", "{}\n")
    git(worker, "add", ".")
    git(worker, "commit", "-m", "data job")
    before = git(worker, "rev-parse", "HEAD")

    result = run_guard(worker, paths_file, "--intent", "docs/data.json")

    assert result.returncode == 0, result.stderr
    assert "STALE" in result.stdout and "restored" in result.stdout
    assert git(worker, "show", "HEAD:" + PATH) == git(worker, "show", "origin/main:" + PATH)
    assert git(worker, "rev-parse", "HEAD") != before
    # The data change this run did author survives the amend.
    assert git(worker, "show", "HEAD:docs/data.json") == "{}"


def test_a_genuine_source_edit_is_left_alone(tmp_path):
    paths_file = tmp_path / "paths.txt"
    worker, _seed = seed(tmp_path, paths_file)
    write(worker, PATH, NEW)
    git(worker, "add", ".")
    git(worker, "commit", "-m", "real edit")
    head = git(worker, "rev-parse", "HEAD")

    result = run_guard(worker, paths_file)

    assert result.returncode == 0, result.stderr
    assert "ok      " + PATH in result.stdout
    assert git(worker, "rev-parse", "HEAD") == head
    assert git(worker, "show", "HEAD:" + PATH) == NEW.strip()


def test_both_sides_edited_fails_closed_without_touching_the_tree(tmp_path):
    paths_file = tmp_path / "paths.txt"
    worker, seed_repo = seed(tmp_path, paths_file)
    advance_remote(seed_repo, worker)
    write(worker, PATH, 'SPLIT = "local"\n')
    git(worker, "add", ".")
    git(worker, "commit", "-m", "competing edit")
    head = git(worker, "rev-parse", "HEAD")

    result = run_guard(worker, paths_file)

    assert result.returncode == 3, (result.stdout, result.stderr)
    assert "CONFLICT" in result.stdout
    assert git(worker, "rev-parse", "HEAD") == head
    assert git(worker, "show", "HEAD:" + PATH) == 'SPLIT = "local"'


def test_check_mode_reports_stale_and_does_not_touch(tmp_path):
    paths_file = tmp_path / "paths.txt"
    worker, seed_repo = seed(tmp_path, paths_file)
    advance_remote(seed_repo, worker)
    write(worker, "docs/data.json", "{}\n")
    git(worker, "add", ".")
    git(worker, "commit", "-m", "data job")
    head = git(worker, "rev-parse", "HEAD")

    result = run_guard(worker, paths_file, "--check")

    assert result.returncode == 3, (result.stdout, result.stderr)
    assert "STALE" in result.stdout and "--check only" in result.stdout
    assert git(worker, "rev-parse", "HEAD") == head


def test_stale_paths_lists_only_the_stale_file(tmp_path):
    paths_file = tmp_path / "paths.txt"
    worker, seed_repo = seed(tmp_path, paths_file)
    advance_remote(seed_repo, worker)
    write(worker, OTHER, 'COST = 8\n')
    git(worker, "add", ".")
    git(worker, "commit", "-m", "edit the other protected file")

    result = run_guard(worker, paths_file, "--stale-paths")

    assert result.returncode == 0, result.stderr
    listed = [line.strip() for line in result.stdout.splitlines() if line.strip()]
    assert listed == [PATH]


def test_no_amend_keeps_head_and_restores_the_index(tmp_path):
    paths_file = tmp_path / "paths.txt"
    worker, seed_repo = seed(tmp_path, paths_file)
    advance_remote(seed_repo, worker)
    write(worker, "docs/data.json", "{}\n")
    git(worker, "add", ".")
    git(worker, "commit", "-m", "data job")
    head = git(worker, "rev-parse", "HEAD")

    result = run_guard(worker, paths_file, "--no-amend")

    assert result.returncode == 0, result.stderr
    assert git(worker, "rev-parse", "HEAD") == head
    assert git(worker, "show", ":" + PATH) == git(worker, "show", "origin/main:" + PATH)


def test_a_path_the_remote_does_not_carry_is_skipped(tmp_path):
    paths_file = tmp_path / "paths.txt"
    worker, _seed = seed(tmp_path, paths_file)
    paths_file.write_text("tools/not_on_remote.py\n", encoding="utf-8")
    write(worker, "docs/data.json", "{}\n")
    git(worker, "add", ".")
    git(worker, "commit", "-m", "data job")
    head = git(worker, "rev-parse", "HEAD")

    result = run_guard(worker, paths_file)

    assert result.returncode == 0, result.stderr
    assert "OK no protected source path is stale" in result.stdout
    assert git(worker, "rev-parse", "HEAD") == head


def test_a_committed_deletion_of_a_protected_file_is_restored(tmp_path):
    paths_file = tmp_path / "paths.txt"
    worker, _seed = seed(tmp_path, paths_file)
    git(worker, "rm", "-q", PATH)
    git(worker, "commit", "-m", "stale index deleted it")

    result = run_guard(worker, paths_file)

    assert result.returncode == 0, result.stderr
    assert "STALE" in result.stdout
    assert git(worker, "show", "HEAD:" + PATH) == OLD.strip()


def test_unrelated_history_without_intent_is_treated_as_stale(tmp_path):
    paths_file = tmp_path / "paths.txt"
    worker, seed_repo = seed(tmp_path, paths_file)
    advance_remote(seed_repo, worker)
    # An orphan branch shares no history with origin/main, so merge-base fails.
    git(worker, "checkout", "--orphan", "side")
    git(worker, "rm", "-rf", "--cached", ".")
    write(worker, PATH, OLD)
    git(worker, "add", "-f", ".")
    git(worker, "commit", "-m", "orphan snapshot")

    result = run_guard(worker, paths_file)

    assert result.returncode == 0, result.stderr
    assert "no merge base" in result.stdout
    assert git(worker, "show", "HEAD:" + PATH) == NEW.strip()


def test_unrelated_history_with_intent_is_left_alone(tmp_path):
    paths_file = tmp_path / "paths.txt"
    worker, seed_repo = seed(tmp_path, paths_file)
    advance_remote(seed_repo, worker)
    git(worker, "checkout", "--orphan", "side")
    git(worker, "rm", "-rf", "--cached", ".")
    write(worker, PATH, OLD)
    git(worker, "add", "-f", ".")
    git(worker, "commit", "-m", "orphan snapshot")
    head = git(worker, "rev-parse", "HEAD")

    result = run_guard(worker, paths_file, "--intent", PATH)

    assert result.returncode == 0, result.stderr
    assert "in this run's authored set" in result.stdout
    assert git(worker, "rev-parse", "HEAD") == head
