"""End-to-end: safe_push.sh must not publish a JSON publisher that resurrects rows.

safe_push.sh is the push helper for every workflow that commits
alpha_engine/data/active_picks.json without safe_commit_push.sh. Until
2026-12-26 the row-set check only ran under --stale-paths (safe_commit_push.sh's
index-only mode), so a stale checkout publishing the book through safe_push.sh
got no row protection at all.

Measured failures it prevents:
  * 2026-12-24, copy-trader commit 51f8bef9671c: resurrected 26 deleted
    atr_percentile_gate_scanner rows and dropped 19 rows another producer had
    just added.
  * 2026-12-26, ml-strategy-reviver: re-added 8 July-dated rows whose
    expires_at had passed months earlier, every 2 hours (fixed in #2823).

The push path must NOT refuse a routine write: the outcome resolver closes
picks (measured 2026-12-26, commit 769c6929ea4d: 71 -> 63 rows, 8 dropped,
0 resurrected) and the pruner archives expired rows. Only a resurrection is a
reversion on this path.
"""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
GUARD = ROOT / "tools" / "hub_vintage_guard.py"
SAFE_PUSH = ROOT / ".github" / "scripts" / "safe_push.sh"

_CANDIDATE = r"C:\Program Files\Git\cmd\git.exe"
GIT = _CANDIDATE if os.path.exists(_CANDIDATE) else shutil.which("git")
_BASHES = [r"C:\Program Files\Git\bin\bash.exe", r"C:\Program Files\Git\usr\bin\bash.exe"]
BASH = next((p for p in _BASHES if os.path.exists(p)), shutil.which("bash"))

HUB = "docs/strategy_hub/strategies_hub.json"
REL = "alpha_engine/data/active_picks.json"
FRESH = "2026-12-26T17:00:00+00:00"
OLD = "2026-07-11T03:54:49+00:00"


def git(repo, *args):
    return subprocess.run(
        [GIT, "-C", str(repo), *args],
        check=True, text=True, capture_output=True, timeout=120,
    ).stdout.strip()


def hub_doc(stamp=FRESH):
    return json.dumps(
        {"protocol": "strategy-hub/v1", "generated_at": stamp,
         "closed_trade_count": 106791, "strategies": []},
        indent=2,
    ) + "\n"


@pytest.fixture
def repos(tmp_path, monkeypatch):
    for key in ("TOKEN_FOR_PUSH", "GH_PAT", "GITHUB_REPOSITORY", "GITHUB_REF_NAME",
                "GITHUB_EVENT_NAME", "GITHUB_REF", "SAFE_PUSH_BRANCH",
                "HUB_VINTAGE_GUARD_JSON_FILES"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setenv("GIT_BIN", GIT)
    monkeypatch.setenv("PYTHON_BIN", sys.executable)
    monkeypatch.setenv("GIT_NET_TIMEOUT", "120")
    monkeypatch.setenv("SAFE_PUSH_BUDGET_SEC", "240")
    monkeypatch.setenv("PATH", str(Path(GIT).parent) + os.pathsep + os.environ.get("PATH", ""))

    remote = tmp_path / "remote.git"
    seed = tmp_path / "seed"
    git(tmp_path, "init", "--bare", "--initial-branch=main", str(remote))
    git(tmp_path, "clone", remote.as_uri(), str(seed))
    git(seed, "config", "user.name", "Test")
    git(seed, "config", "user.email", "test@example.invalid")
    (seed / HUB).parent.mkdir(parents=True, exist_ok=True)
    (seed / HUB).write_text(hub_doc(), encoding="utf-8")
    git(seed, "add", ".")
    git(seed, "commit", "-m", "remote hub")
    git(seed, "push", "origin", "main")

    worker = tmp_path / "worker"
    git(tmp_path, "clone", remote.as_uri(), str(worker))
    git(worker, "config", "user.name", "Test")
    git(worker, "config", "user.email", "test@example.invalid")
    (worker / "tools").mkdir(exist_ok=True)
    shutil.copy2(GUARD, worker / "tools" / "hub_vintage_guard.py")
    (worker / ".github" / "scripts").mkdir(parents=True, exist_ok=True)
    shutil.copy2(SAFE_PUSH, worker / ".github" / "scripts" / "safe_push.sh")
    return remote, worker


def rows(ids, stamp, strategy="copy_trader"):
    return [{"id": i, "strategy": strategy, "symbol": i.upper().replace("-", ""),
             "direction": "LONG", "entry_price": 1.0 + n, "last_checked": stamp}
            for n, i in enumerate(ids)]


def origin_rows():
    return rows(["ct-%02d" % i for i in range(48)], FRESH) + \
        rows(["tr-%02d" % i for i in range(19)], FRESH, "trial_runner")


def stale_overlay_rows():
    """Resurrects 26 old atr rows origin deleted; drops the 19 tr rows."""
    return rows(["ct-%02d" % i for i in range(48)], FRESH) + \
        rows(["atr-%02d" % i for i in range(26)], OLD, "atr_percentile_gate_scanner")


def publish_origin_rows(worker, book):
    path = worker / REL
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(book), encoding="utf-8")
    git(worker, "add", "--", REL)
    git(worker, "commit", "-m", "origin: book")
    git(worker, "push", "origin", "main")


def run_safe_push(worker):
    return subprocess.run(
        [BASH, str(worker / ".github" / "scripts" / "safe_push.sh")],
        cwd=str(worker), capture_output=True, text=True, timeout=600,
        env=dict(os.environ),
    )


def pushed_book(remote):
    return json.loads(git(remote, "show", "main:" + REL))


def test_safe_push_restores_a_resurrecting_publisher(repos):
    remote, worker = repos
    publish_origin_rows(worker, origin_rows())

    path = worker / REL
    path.write_text(json.dumps(stale_overlay_rows()), encoding="utf-8")
    git(worker, "add", "--", REL)
    git(worker, "commit", "-m", "stale job")

    result = run_safe_push(worker)
    output = result.stdout + result.stderr

    assert result.returncode == 0, output
    assert "resurrects 26 row(s)" in output, output
    ids = {row["id"] for row in pushed_book(remote)}
    assert not {i for i in ids if i.startswith("atr-")}, output
    assert {"tr-%02d" % i for i in range(19)} <= ids, output


def test_safe_push_allows_a_routine_close(repos):
    remote, worker = repos
    origin = origin_rows()
    publish_origin_rows(worker, origin)

    path = worker / REL
    path.write_text(json.dumps(origin[8:]), encoding="utf-8")  # 8 closed by the resolver
    git(worker, "add", "--", REL)
    git(worker, "commit", "-m", "resolver closed 8")

    result = run_safe_push(worker)
    output = result.stdout + result.stderr

    assert result.returncode == 0, output
    assert "restored" not in output, output
    assert len(pushed_book(remote)) == len(origin) - 8, output
