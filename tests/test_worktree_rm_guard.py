"""Tests for tools/worktree_rm_guard.py.

The guard exists because `rm -rf C:/c` deleted three registered worktrees of this
repo in one command (2026-12-24). Every test builds a real repository in a temp
directory and asks the guard about real paths: the thing under test IS git's
registration bookkeeping, so a stubbed `git worktree list` would pin the parser
while leaving the incident unguarded.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys

import pytest

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, REPO_ROOT)

from tools import worktree_rm_guard as guard  # noqa: E402


def _git(cwd, *args):
    proc = subprocess.run(
        ["git", *args], cwd=str(cwd), capture_output=True, text=True, timeout=120
    )
    assert proc.returncode == 0, f"git {' '.join(args)} failed: {proc.stderr}"
    return proc.stdout


def _repo(root):
    root.mkdir(parents=True, exist_ok=True)
    repo = root / "repo"
    repo.mkdir()
    _git(repo, "init", "-q")
    _git(repo, "config", "user.email", "guard@example.invalid")
    _git(repo, "config", "user.name", "Guard Test")
    _git(repo, "config", "commit.gpgsign", "false")
    (repo / "file.txt").write_text("base\n")
    _git(repo, "add", "file.txt")
    _git(repo, "commit", "-qm", "base")
    return repo


@pytest.fixture()
def repo(tmp_path):
    return _repo(tmp_path)


def test_registered_worktree_is_refused(repo, tmp_path):
    """Exact shape: the target itself is a live registration."""
    wt = tmp_path / "wt-alpha"
    _git(repo, "worktree", "add", "-q", "-b", "feat/alpha", str(wt))

    report = guard.check_targets([str(wt)], repo=str(repo))

    assert report["refused"] is True
    assert [m["kind"] for m in report["targets"][0]["matches"]] == ["is-worktree"]
    assert report["targets"][0]["matches"][0]["branch"] == "feat/alpha"


def test_parent_of_registered_worktree_is_refused(repo, tmp_path):
    """The 2026-12-24 incident: the deleted directory was the PARENT of the trees."""
    holder = tmp_path / "holder"
    holder.mkdir()
    wt = holder / "wt-beta"
    _git(repo, "worktree", "add", "-q", "-b", "feat/beta", str(wt))

    report = guard.check_targets([str(holder)], repo=str(repo))

    assert report["refused"] is True
    matches = report["targets"][0]["matches"]
    assert [m["kind"] for m in matches] == ["contains-worktree"]
    assert [guard._norm(m["path"]) for m in matches] == [guard._norm(str(wt))]


def test_deleting_the_repo_root_itself_is_refused(repo):
    """A repo root is the main worktree, so it is registered too."""
    assert guard.check_targets([str(repo)], repo=str(repo))["refused"] is True


def test_sibling_with_a_shared_name_prefix_is_safe(repo, tmp_path):
    """`wt` vs `wt2`: compared per path component, not by string prefix."""
    holder = tmp_path / "wt"
    holder.mkdir()
    _git(repo, "worktree", "add", "-q", "-b", "feat/gamma", str(holder / "gamma"))
    lookalike = tmp_path / "wt2"

    report = guard.check_targets([str(lookalike)], repo=str(repo))

    assert report["refused"] is False
    assert report["targets"][0]["matches"] == []


def test_plain_directory_inside_the_repo_is_safe(repo, tmp_path):
    inside = repo / "sub" / "scratch"
    inside.mkdir(parents=True)

    report = guard.check_targets([str(inside)], repo=str(repo))

    assert report["refused"] is False
    assert report["targets"][0]["verdict"] == "safe"


def test_checkout_of_another_repository_is_refused(repo, tmp_path):
    """Registrations are per-repository: a clone under the target is invisible to
    `git worktree list` of `repo`, yet deleting it destroys a working tree."""
    holder = tmp_path / "holder"
    holder.mkdir()
    other = _repo(tmp_path / "other")  # a second repository, unrelated to `repo`
    (other / "payload.txt").write_text("work\n")
    _git(other, "add", "payload.txt")
    _git(other, "commit", "-qm", "payload")
    _git(tmp_path, "clone", "-q", str(other), str(holder / "clone"))

    report = guard.check_targets([str(holder)], repo=str(repo))

    assert report["refused"] is True
    kinds = [m["kind"] for m in report["targets"][0]["matches"]]
    assert kinds == ["git-link-repo-root"]
    assert report["targets"][0]["matches"][0]["path"].endswith(".git")


def test_worktree_of_another_repository_is_found_without_any_registry(tmp_path):
    """No repository above the target: the `.git` FILE left by a worktree is the
    only evidence, and it must still refuse - this is the C:/c shape with the
    owning repository gone or unknown."""
    other = _repo(tmp_path / "other")
    holder = tmp_path / "stray"
    holder.mkdir()
    _git(other, "worktree", "add", "-q", "-b", "feat/stray", str(holder / "wt"))

    report = guard.check_targets([str(holder)])

    assert report["refused"] is True
    assert report["unverified"] is False
    assert [m["kind"] for m in report["targets"][0]["matches"]] == ["git-link-checkout-link"]


def test_truncated_walk_refuses_instead_of_guessing(repo, tmp_path):
    """A walk that hits --max-dirs must not answer 'safe' on partial knowledge."""
    holder = tmp_path / "wide"
    (holder / "deep").mkdir(parents=True)
    for i in range(12):
        (holder / "deep").mkdir(exist_ok=True)
    for i in range(12):
        (holder / "deep" / f"d{i}").mkdir()

    report = guard.check_targets([str(holder)], repo=str(repo), max_dirs=3)

    assert report["refused"] is True
    assert report["targets"][0]["matches"][-1]["kind"] == "git-link-walk-truncated"


def test_path_outside_any_repo_is_unverified_not_safe(tmp_path):
    """Outside a repository nothing can be read, so the answer is 'cannot verify'."""
    lonely = tmp_path / "no-repo-here"
    lonely.mkdir()

    report = guard.check_targets([str(lonely)])

    assert report["refused"] is False
    assert report["unverified"] is True
    assert report["targets"][0]["verdict"] == "unverified"


def test_other_spelling_of_a_worktree_path_is_refused(repo, tmp_path):
    """A path that resolves to the worktree must refuse however it is spelled."""
    wt = tmp_path / "wt-delta"
    _git(repo, "worktree", "add", "-q", "-b", "feat/delta", str(wt))
    dotted = os.path.join(str(wt), ".", "..", "wt-delta")

    assert guard.check_targets([dotted], repo=str(repo))["refused"] is True


def test_lock_reason_is_reported(repo, tmp_path):
    wt = tmp_path / "wt-eps"
    _git(repo, "worktree", "add", "-q", "-b", "feat/eps", str(wt))
    _git(repo, "worktree", "lock", "--reason", "held by another worker", str(wt))

    match = guard.check_targets([str(wt)], repo=str(repo))["targets"][0]["matches"][0]

    assert match["locked"] == "held by another worker"


def test_exit_codes_gate_a_shell(repo, tmp_path, capsys):
    holder = tmp_path / "holder"
    holder.mkdir()
    _git(repo, "worktree", "add", "-q", "-b", "feat/zeta", str(holder / "wt-zeta"))
    safe = repo / "unused"
    safe.mkdir()

    assert guard.main(["--repo", str(repo), str(safe)]) == guard.EXIT_SAFE
    assert guard.main(["--repo", str(repo), str(holder)]) == guard.EXIT_REFUSED
    assert guard.main([str(tmp_path / "nowhere-at-all")]) == guard.EXIT_UNVERIFIED
    assert guard.main(["--repo", str(repo), "--json", str(holder)]) == guard.EXIT_REFUSED
    assert "DO NOT DELETE" in capsys.readouterr().err


def test_human_output_names_the_retirement_command(repo, tmp_path, capsys):
    wt = tmp_path / "wt-eta"
    _git(repo, "worktree", "add", "-q", "-b", "feat/eta", str(wt))

    guard.main(["--repo", str(repo), str(wt)])
    out = capsys.readouterr().out

    assert "git worktree remove" in out
    assert "feat/eta" in out


def test_list_mode_returns_every_registration(repo, tmp_path):
    _git(repo, "worktree", "add", "-q", "-b", "feat/theta", str(tmp_path / "wt-theta"))

    entries, err = guard.list_worktrees(str(repo))

    assert err == ""
    assert {os.path.basename(e["path"]) for e in entries} >= {"repo", "wt-theta"}


def test_pruned_worktree_leaves_nothing_to_refuse(repo, tmp_path):
    """Division of labour: prune is the repair, the guard only refuses live ones."""
    wt = tmp_path / "wt-iota"
    _git(repo, "worktree", "add", "-q", "-b", "feat/iota", str(wt))
    shutil.rmtree(wt)
    _git(repo, "worktree", "prune")

    report = guard.check_targets([str(wt)], repo=str(repo))

    assert report["refused"] is False
    assert report["targets"][0]["verdict"] == "safe"


def test_json_report_is_pinned(repo, tmp_path, capsys):
    wt = tmp_path / "wt-kappa"
    _git(repo, "worktree", "add", "-q", "-b", "feat/kappa", str(wt))

    guard.main(["--repo", str(repo), "--json", str(wt)])
    payload = json.loads(capsys.readouterr().out)

    assert payload["refused"] is True
    assert payload["targets"][0]["resolved"] == guard._norm(str(wt))
    assert payload["targets"][0]["matches"][0]["kind"] == "is-worktree"
