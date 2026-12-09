"""Contract tests for tools/gha_dead_endpoint_guard.py.

The defect these pin: a scheduled workflow whose every failure is downgraded to
`::warning::` (or swallowed by `python3 -c "... except: ..."`) reports success
while calling endpoints that return HTTP 404. daily-stock-refresh.yml and
track-quick-picks.yml did that twice a weekday until 2026-12-08; the guard fails
the lint gate if an active workflow starts calling that surface again.
"""
from __future__ import annotations

from pathlib import Path

from tools import gha_dead_endpoint_guard as guard

REPO_ROOT = Path(__file__).resolve().parent.parent
WORKFLOWS = REPO_ROOT / ".github" / "workflows"


def test_no_active_workflow_references_a_dead_path():
    count, hits = guard.scan(WORKFLOWS)
    assert count >= guard.MIN_ACTIVE_WORKFLOWS, (
        f"only {count} active workflows on disk; the guard would pass over nothing"
    )
    assert hits == [], "active workflows still call the dead findstocks/api surface:\n" + "\n".join(hits)


def test_scan_text_catches_each_dead_path():
    for needle in guard.DEAD_PATHS:
        hits = guard.scan_text("wf.yml", f"        RESULT=$(curl -s https://findtorontoevents.ca{needle})\n")
        assert len(hits) == 1, f"{needle} was not flagged"


def test_comment_lines_are_history_not_calls():
    hits = guard.scan_text("wf.yml", "# retired: it used to curl /findstocks/api/daily_refresh.php\n")
    assert hits == []


<<<<<<< HEAD
def test_retired_workflows_are_not_scanned():
    retired = sorted(WORKFLOWS.glob("*.yml.disabled"))
=======
def _retired_files() -> list[Path]:
    """Retired workflow files, wherever the archive keeps them.

    #1673 moved 21 inert files into `.github/workflows/disabled/`, so a
    top-level `*.yml.disabled` glob alone now finds nothing and these two
    tests went red on main. Both layouts are retired; scan both.
    """
    return sorted(WORKFLOWS.glob("*.yml.disabled")) \
        + sorted((WORKFLOWS / "disabled").glob("*.yml.disabled")) \
        + sorted(WORKFLOWS.glob("*.yml.retired"))


def test_retired_workflows_are_not_scanned():
    retired = _retired_files()
>>>>>>> origin/main
    assert retired, "expected at least one retired workflow on disk"
    for path in retired:
        assert path not in guard.active_workflows(WORKFLOWS)


def test_retired_daily_refresh_and_quick_picks_exist():
<<<<<<< HEAD
    names = {p.name for p in WORKFLOWS.glob("*.yml.disabled")}
=======
    names = {p.name for p in _retired_files()}
>>>>>>> origin/main
    assert "daily-stock-refresh.yml.disabled" in names
    assert "track-quick-picks.yml.disabled" in names


def test_guard_fails_when_the_floor_is_undershot(tmp_path):
    # An empty dir is the one input that must never read as a green sweep.
    assert guard.main(["--workflows-dir", str(tmp_path)]) == 1


def test_guard_fails_on_a_hit(tmp_path):
    for i in range(guard.MIN_ACTIVE_WORKFLOWS):
        (tmp_path / f"wf{i}.yml").write_text("name: x\non: workflow_dispatch\n", encoding="utf-8")
    (tmp_path / "bad.yml").write_text(
        "run: curl https://findtorontoevents.ca/findstocks/api/quick_picks.php\n", encoding="utf-8"
    )
    assert guard.main(["--workflows-dir", str(tmp_path)]) == 1
