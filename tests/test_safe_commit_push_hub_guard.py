"""End-to-end: safe_commit_push must not publish an older hub than the remote tip.

Measured failure (2026-12-09): commit e61c7985 moved main's hub from generated_at
16:30:58Z / 106,791 fills to 14:16:30Z / 106,790 and dropped instrument_coverage,
because a job that checked out earlier integrated its stale copy over the newer
one. The helper now runs tools/hub_vintage_guard.py before every push.
"""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

import pytest


ROOT = Path(__file__).resolve().parents[1]
HELPER = ROOT / ".github" / "scripts" / "safe_commit_push.sh"
GUARD = ROOT / "tools" / "hub_vintage_guard.py"
_CANDIDATE = r"C:\Program Files\Git\cmd\git.exe"
GIT = _CANDIDATE if os.path.exists(_CANDIDATE) else shutil.which("git")
_BASHES = [r"C:\Program Files\Git\bin\bash.exe", r"C:\Program Files\Git\usr\bin\bash.exe"]
BASH = next((p for p in _BASHES if os.path.exists(p)), shutil.which("bash"))

HUB = "docs/strategy_hub/strategies_hub.json"
NEW_STAMP = "2026-12-09T16:30:58+00:00"
OLD_STAMP = "2026-12-09T14:16:30+00:00"


def git(repo, *args):
    return subprocess.run(
        [GIT, "-C", str(repo), *args],
        check=True, text=True, capture_output=True, timeout=60,
    ).stdout.strip()


def hub_doc(stamp, fills):
    return json.dumps(
        {"protocol": "strategy-hub/v1", "generated_at": stamp,
         "closed_trade_count": fills, "strategies": []},
        indent=2,
    ) + "\n"


@pytest.fixture
def repos(tmp_path, monkeypatch):
    for key in ("TOKEN_FOR_PUSH", "GH_PAT", "GITHUB_REPOSITORY", "GITHUB_REF_NAME",
                "GITHUB_EVENT_NAME", "GITHUB_REF", "SAFE_PUSH_BRANCH"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setenv("SAFE_COMMIT_INITIAL_JITTER_MAX", "0")
    monkeypatch.setenv("GIT_BIN", GIT)
    # the helper probes for a spawnable interpreter; this host has none on PATH
    monkeypatch.setenv("PYTHON_BIN", sys.executable)
    monkeypatch.setenv("PATH", str(Path(GIT).parent) + os.pathsep + os.environ.get("PATH", ""))

    remote = tmp_path / "remote.git"
    seed = tmp_path / "seed"
    git(tmp_path, "init", "--bare", "--initial-branch=main", str(remote))
    git(tmp_path, "clone", remote.as_uri(), str(seed))
    git(seed, "config", "user.name", "Test")
    git(seed, "config", "user.email", "test@example.invalid")
    (seed / HUB).parent.mkdir(parents=True, exist_ok=True)
    (seed / HUB).write_text(hub_doc(NEW_STAMP, 106791), encoding="utf-8")
    git(seed, "add", ".")
    git(seed, "commit", "-m", "remote hub")
    git(seed, "push", "origin", "main")

    worker = tmp_path / "worker"
    git(tmp_path, "clone", remote.as_uri(), str(worker))
    git(worker, "config", "user.name", "Test")
    git(worker, "config", "user.email", "test@example.invalid")
    # the helper invokes tools/hub_vintage_guard.py relative to its checkout
    (worker / "tools").mkdir(exist_ok=True)
    shutil.copy2(GUARD, worker / "tools" / "hub_vintage_guard.py")
    return remote, worker


def stage_stale_hub(worker):
    (worker / HUB).write_text(hub_doc(OLD_STAMP, 106790), encoding="utf-8")


def run_helper(worker, *files, **extra_env):
    env = dict(os.environ)
    env.update(extra_env)
    return subprocess.run(
        [BASH, str(HELPER), "chore: stale job", *(files or (HUB,))],
        cwd=str(worker), capture_output=True, text=True, timeout=300, env=env,
    )


def pushed_stamp(remote):
    return json.loads(git(remote, "show", "main:" + HUB))["generated_at"]


def test_normal_mode_keeps_the_remote_hub(repos):
    remote, worker = repos
    stage_stale_hub(worker)
    result = run_helper(worker)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "STALE" in (result.stdout + result.stderr)
    assert pushed_stamp(remote) == NEW_STAMP


def test_index_only_mode_keeps_the_remote_hub(repos):
    remote, worker = repos
    stage_stale_hub(worker)
    result = run_helper(worker, SAFE_COMMIT_INDEX_ONLY="1", SAFE_COMMIT_FETCH_DEPTH="5")
    assert result.returncode == 0, result.stdout + result.stderr
    assert "older than" in (result.stdout + result.stderr)
    assert pushed_stamp(remote) == NEW_STAMP


def test_index_only_stale_whole_file_publisher_keeps_origin_rows(repos):
    """A caller-supplied whole-file JSON publisher (e.g. active_picks.json) must not
    revert rows another producer added or resurrect rows it removed.

    Origin has rowB added and rowA removed relative to the worker's stale working
    copy. Index-only assembly with the real helper must keep origin's copy: the
    pushed tree contains rowB and not rowA.
    """
    remote, worker = repos
    ap = "alpha_engine/data/active_picks.json"
    ap_path = worker / ap
    ap_path.parent.mkdir(parents=True, exist_ok=True)

    def picks(symbols, stamp):
        return json.dumps(
            [{"symbol": s, "strategy": "s", "direction": "LONG",
              "last_checked": stamp, "timestamp": stamp} for s in symbols],
            indent=1,
        ) + "\n"

    # origin: rowB present, rowA removed; hub stays current
    ap_path.write_text(picks(["rowB"], NEW_STAMP), encoding="utf-8")
    git(worker, "add", "--", ap)
    git(worker, "commit", "-m", "origin publisher state")
    git(worker, "push", "origin", "main")

    # worker's on-disk copy is stale: still has rowA, lacks rowB
    ap_path.write_text(picks(["rowA"], OLD_STAMP), encoding="utf-8")

    result = run_helper(
        worker, ap,
        SAFE_COMMIT_INDEX_ONLY="1", SAFE_COMMIT_FETCH_DEPTH="5",
    )
    assert result.returncode == 0, result.stdout + result.stderr

    pushed = json.loads(git(remote, "show", "main:" + ap))
    symbols = {row["symbol"] for row in pushed}
    assert "rowB" in symbols, result.stdout + result.stderr
    assert "rowA" not in symbols, result.stdout + result.stderr
    assert "keeping origin's copy of %s" % ap in (result.stdout + result.stderr)
