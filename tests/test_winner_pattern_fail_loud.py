"""winner-pattern-scanner must go red when its write/push path loses data (issue #2774).

Before 2026-12-26 the workflow could stay green while the scan output was lost:

- ``Check for changes`` was one line
  ``git diff --quiet ... 2>/dev/null && echo changed=false || echo changed=true``:
  a git ERROR (exit 128/129) was reported as ``changed=true`` and git's stderr was hidden.
- ``Commit results`` warned and ``exit 0`` when nothing was staged, so ``safe_push.sh``
  exited 0 with nothing to push.
- ``winner_pattern_strategy.py`` reset ``precursor_history.json`` / ``active_picks.json``
  to ``[]`` when they could not be parsed, so the next write replaced real state.

The workflow step text is extracted from the YAML and executed for real in a scratch
git repo (a stubbed ``safe_push.sh``), the same way
``tests/test_deploy_riseoftheclaw_push_mask.py`` tests its workflow.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

REPO = Path(__file__).resolve().parents[1]
WORKFLOW = REPO / ".github" / "workflows" / "winner-pattern-scanner.yml"
OUTPUT_FILES = [
    "alpha_engine/data/precursor_picks.json",
    "alpha_engine/data/precursor_history.json",
    "alpha_engine/data/active_picks.json",
]


def _step_script(name: str) -> str:
    data = yaml.safe_load(WORKFLOW.read_text())
    steps = data["jobs"]["winner-pattern-scan"]["steps"]
    step = next((s for s in steps if s.get("name") == name), None)
    assert step is not None, f"step {name!r} is gone from the workflow"
    return step["run"]


def _run(script: str, cwd: Path, github_output: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["bash", "-e", "-c", script],
        cwd=cwd,
        capture_output=True,
        text=True,
        env={
            "PATH": "/usr/local/bin:/usr/bin:/bin",
            "HOME": str(cwd),
            "GITHUB_OUTPUT": str(github_output),
        },
    )


def _git(repo: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True, text=True)


@pytest.fixture()
def repo(tmp_path: Path) -> Path:
    r = tmp_path / "repo"
    (r / "alpha_engine" / "data").mkdir(parents=True)
    _git(r, "init", "-q", "-b", "main")
    _git(r, "config", "user.email", "t@example.invalid")
    _git(r, "config", "user.name", "T")
    for f in OUTPUT_FILES:
        (r / f).write_text("[]\n")
    scripts = r / ".github" / "scripts"
    scripts.mkdir(parents=True)
    (scripts / "safe_push.sh").write_text("echo SAFE_PUSH_CALLED\n")
    _git(r, "add", "-A")
    _git(r, "commit", "-q", "-m", "base")
    return r


# ---------------------------------------------------------------------------
# Check for changes
# ---------------------------------------------------------------------------

def test_check_for_changes_reports_unchanged(repo: Path, tmp_path: Path) -> None:
    out = tmp_path / "out.txt"
    res = _run(_step_script("Check for changes"), repo, out)
    assert res.returncode == 0, res.stderr
    assert out.read_text().strip() == "changed=false"


def test_check_for_changes_reports_changed(repo: Path, tmp_path: Path) -> None:
    (repo / OUTPUT_FILES[0]).write_text('[{"id": "x"}]\n')
    out = tmp_path / "out.txt"
    res = _run(_step_script("Check for changes"), repo, out)
    assert res.returncode == 0, res.stderr
    assert out.read_text().strip() == "changed=true"


def test_check_for_changes_fails_on_git_error(tmp_path: Path) -> None:
    """Not a git repo: git diff exits 129. The old one-liner said changed=true then
    let the commit step run; the step must now fail and say why."""
    out = tmp_path / "out.txt"
    res = _run(_step_script("Check for changes"), tmp_path, out)
    assert res.returncode != 0
    assert "::error title=winner-pattern::git diff failed" in res.stdout
    assert not out.exists() or "changed=" not in out.read_text()


# ---------------------------------------------------------------------------
# Commit results
# ---------------------------------------------------------------------------

def test_commit_results_commits_and_pushes(repo: Path, tmp_path: Path) -> None:
    (repo / OUTPUT_FILES[0]).write_text('[{"id": "x"}]\n')
    out = tmp_path / "out.txt"
    res = _run(_step_script("Commit results"), repo, out)
    assert res.returncode == 0, res.stdout + res.stderr
    assert "SAFE_PUSH_CALLED" in res.stdout
    log = subprocess.run(["git", "log", "-1", "--format=%s"], cwd=repo,
                         capture_output=True, text=True).stdout
    assert "Winner pattern scan" in log and "1 picks" in log


def test_commit_results_fails_when_nothing_is_staged(repo: Path, tmp_path: Path) -> None:
    """changed=true said there was a diff, but the index is empty: the old code
    warned and exited 0; now the job must fail."""
    out = tmp_path / "out.txt"
    res = _run(_step_script("Commit results"), repo, out)
    assert res.returncode != 0
    assert "nothing is staged" in res.stdout
    assert "SAFE_PUSH_CALLED" not in res.stdout


def test_commit_results_names_missing_output_files(repo: Path, tmp_path: Path) -> None:
    (repo / OUTPUT_FILES[1]).unlink()
    (repo / OUTPUT_FILES[0]).write_text('[{"id": "x"}]\n')
    out = tmp_path / "out.txt"
    res = _run(_step_script("Commit results"), repo, out)
    assert res.returncode == 0, res.stdout + res.stderr
    assert "expected output alpha_engine/data/precursor_history.json does not exist" in res.stdout


def test_commit_results_fails_when_commit_fails(repo: Path, tmp_path: Path) -> None:
    hook = repo / ".git" / "hooks" / "pre-commit"
    hook.write_text("#!/bin/sh\necho 'hook says no' >&2\nexit 1\n")
    hook.chmod(0o755)
    (repo / OUTPUT_FILES[0]).write_text('[{"id": "x"}]\n')
    out = tmp_path / "out.txt"
    res = _run(_step_script("Commit results"), repo, out)
    assert res.returncode != 0
    assert "::error title=winner-pattern::commit failed" in res.stdout
    assert "SAFE_PUSH_CALLED" not in res.stdout


# ---------------------------------------------------------------------------
# winner_pattern_strategy.py: never overwrite state it could not read
# ---------------------------------------------------------------------------

@pytest.fixture()
def wps(monkeypatch, tmp_path):
    sys.path.insert(0, str(REPO / "alpha_engine"))
    try:
        import winner_pattern_strategy as m
    finally:
        sys.path.pop(0)
    data = tmp_path / "data"
    data.mkdir()
    monkeypatch.setattr(m, "DATA_DIR", data)
    monkeypatch.setattr(m, "PRECURSOR_PICKS_PATH", data / "precursor_picks.json")
    monkeypatch.setattr(m, "PRECURSOR_HISTORY_PATH", data / "precursor_history.json")
    monkeypatch.setattr(m, "ACTIVE_PICKS_PATH", data / "active_picks.json")
    return m


def test_load_json_list_missing_file_is_empty(wps) -> None:
    assert wps._load_json_list(wps.ACTIVE_PICKS_PATH, "active picks") == []


def test_load_json_list_corrupt_file_raises(wps) -> None:
    wps.ACTIVE_PICKS_PATH.write_text("{not json")
    with pytest.raises(RuntimeError, match="cannot be read"):
        wps._load_json_list(wps.ACTIVE_PICKS_PATH, "active picks")


def test_load_json_list_non_list_raises(wps) -> None:
    wps.PRECURSOR_HISTORY_PATH.write_text('{"a": 1}')
    with pytest.raises(RuntimeError, match="expected a list"):
        wps._load_json_list(wps.PRECURSOR_HISTORY_PATH, "precursor history")


def test_merge_does_not_overwrite_unreadable_active_picks(wps) -> None:
    wps.ACTIVE_PICKS_PATH.write_text("{truncated")
    pick = {"id": "p1", "symbol": "BTCUSDT", "strategy": "winner_pattern_precursor",
            "confidence": 0.9}
    with pytest.raises(RuntimeError):
        wps.merge_into_active_picks([pick])
    assert wps.ACTIVE_PICKS_PATH.read_text() == "{truncated"


def test_history_append_keeps_existing_entries(wps) -> None:
    wps.PRECURSOR_HISTORY_PATH.write_text(json.dumps([{"id": "old"}]))
    wps._append_to_history([{"id": "new"}])
    assert json.loads(wps.PRECURSOR_HISTORY_PATH.read_text()) == [{"id": "old"}, {"id": "new"}]
