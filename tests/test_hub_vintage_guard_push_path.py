"""The push path must refuse a JSON publisher that resurrects rows main deleted.

safe_push.sh is the push helper for every workflow that commits active_picks.json
without safe_commit_push.sh. Before 2026-12-26 the row-set check only ran under
--stale-paths (safe_commit_push.sh's index-only mode), so a stale checkout
publishing the book through safe_push.sh got no row protection at all.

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

ROOT = Path(__file__).resolve().parents[1]
GUARD = ROOT / "tools" / "hub_vintage_guard.py"
SAFE_PUSH = ROOT / ".github" / "scripts" / "safe_push.sh"

_CANDIDATE = r"C:\Program Files\Git\cmd\git.exe"
GIT = _CANDIDATE if os.path.exists(_CANDIDATE) else shutil.which("git")

HUB = "docs/strategy_hub/strategies_hub.json"
REL = "alpha_engine/data/active_picks.json"
FRESH = "2026-12-26T17:00:00+00:00"
OLD = "2026-07-11T03:54:49+00:00"


def git(repo, *args):
    return subprocess.run(
        [GIT, "-C", str(repo), *args],
        check=True, text=True, capture_output=True, timeout=120,
    ).stdout.strip()


def hub_doc(stamp="2026-12-26T17:00:00+00:00"):
    return json.dumps(
        {"protocol": "strategy-hub/v1", "generated_at": stamp,
         "closed_trade_count": 106791, "strategies": []},
        indent=2,
    ) + "\n"


def seed_remote(tmp_path):
    """Bare remote + worker clone whose origin/main carries the hub and REL."""
    env = {"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}
    for key, value in env.items():
        os.environ.setdefault(key, value)
    remote = tmp_path / "remote.git"
    seed = tmp_path / "seed"
    git(tmp_path, "init", "--bare", "--initial-branch=main", str(remote))
    git(tmp_path, "clone", remote.as_uri(), str(seed))
    git(seed, "config", "user.name", "Test")
    git(seed, "config", "user.email", "test@example.invalid")
    hub = seed / HUB
    hub.parent.mkdir(parents=True, exist_ok=True)
    hub.write_text(hub_doc(), encoding="utf-8")
    worker = tmp_path / "worker"
    git(tmp_path, "clone", remote.as_uri(), str(worker))
    git(worker, "config", "user.name", "Test")
    git(worker, "config", "user.email", "test@example.invalid")
    return worker


def publish_origin_rows(worker, rows):
    path = worker / REL
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(rows), encoding="utf-8")
    git(worker, "add", "--", REL)
    git(worker, "commit", "-m", "origin: book")
    git(worker, "push", "origin", "main")


def run_guard(worker, *extra):
    env = dict(os.environ)
    env["GIT_BIN"] = GIT
    return subprocess.run(
        [sys.executable, str(GUARD), "--repo", str(worker), "--ref", "origin/main", *extra],
        capture_output=True, text=True, timeout=120, env=env,
    )


def _rows(ids, stamp, strategy="copy_trader"):
    return [{"id": i, "strategy": strategy, "symbol": i.upper(), "direction": "LONG",
             "entry_price": 1.0 + n, "last_checked": stamp} for n, i in enumerate(ids)]


def _origin_rows():
    return _rows(["ct-%02d" % i for i in range(48)], FRESH) + \
        _rows(["tr-%02d" % i for i in range(19)], FRESH, "trial_runner")


def _stale_overlay_rows():
    """Resurrects 26 old atr rows origin deleted; drops the 19 tr rows."""
    return _rows(["ct-%02d" % i for i in range(48)], FRESH) + \
        _rows(["atr-%02d" % i for i in range(26)], OLD, "atr_percentile_gate_scanner")


def test_push_mode_refuses_a_resurrecting_json_publisher(tmp_path):
    """Default (push) mode + --json-file: the stale copy is restored, commit amended."""
    worker = seed_remote(tmp_path)
    publish_origin_rows(worker, _origin_rows())

    path = worker / REL
    path.write_text(json.dumps(_stale_overlay_rows()), encoding="utf-8")
    git(worker, "add", "--", REL)
    git(worker, "commit", "-m", "stale job")
    head_before = git(worker, "rev-parse", "HEAD")

    result = run_guard(worker, "--json-file", REL)

    assert result.returncode == 0, result.stderr
    assert "restored 1 JSON publisher(s)" in result.stdout
    assert "resurrects 26 row(s)" in result.stderr
    # the pushed commit now carries origin's copy, and HEAD was amended
    assert git(worker, "show", "HEAD:" + REL) == git(worker, "show", "origin/main:" + REL)
    assert git(worker, "rev-parse", "HEAD") != head_before


def test_push_mode_allows_a_routine_close(tmp_path):
    """A push that only DROPS rows (outcome resolver / pruner) is not a reversion."""
    worker = seed_remote(tmp_path)
    origin_rows = _origin_rows()
    publish_origin_rows(worker, origin_rows)

    path = worker / REL
    path.write_text(json.dumps(origin_rows[8:]), encoding="utf-8")  # 8 closed
    git(worker, "add", "--", REL)
    git(worker, "commit", "-m", "resolver closed 8")
    head_before = git(worker, "rev-parse", "HEAD")

    result = run_guard(worker, "--json-file", REL)

    assert result.returncode == 0, result.stderr
    assert "restored" not in result.stdout
    assert git(worker, "rev-parse", "HEAD") == head_before
    assert len(json.loads(path.read_text(encoding="utf-8"))) == len(origin_rows) - 8


def test_push_mode_check_only_does_not_touch_the_commit(tmp_path):
    worker = seed_remote(tmp_path)
    publish_origin_rows(worker, _origin_rows())
    path = worker / REL
    path.write_text(json.dumps(_stale_overlay_rows()), encoding="utf-8")
    git(worker, "add", "--", REL)
    git(worker, "commit", "-m", "stale job")
    head_before = git(worker, "rev-parse", "HEAD")

    result = run_guard(worker, "--check", "--json-file", REL)

    assert result.returncode == 0, result.stderr
    assert "resurrects 26 row(s)" in result.stderr
    assert git(worker, "rev-parse", "HEAD") == head_before


def test_safe_push_wires_json_publishers_into_the_guard():
    """safe_push.sh must hand the guard the JSON files this push changes."""
    script = SAFE_PUSH.read_text(encoding="utf-8")
    guard_lines = [
        line for line in script.splitlines()
        if "hub_vintage_guard.py" in line and not line.lstrip().startswith("#")
    ]
    assert guard_lines, "safe_push.sh no longer calls the hub vintage guard"
    assert any("_hg_json_args" in line for line in guard_lines), guard_lines
    assert "--json-file" in script
