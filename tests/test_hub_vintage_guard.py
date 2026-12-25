"""The hub vintage guard must never let a stale checkout publish an older board.

Measured failure it prevents (2026-12-09): commit e61c7985 moved main's hub from
generated_at 16:30:58Z / 106,791 fills back to 14:16:30Z / 106,790 fills and
dropped the instrument_coverage block, because a job checked out before the
exploration regen integrated its stale copy over the newer one.
"""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]
GUARD = ROOT / "tools" / "hub_vintage_guard.py"

# This host's PATH resolves `git` to a blocked MSYS binary; a Windows checkout has
# the real one here. CI keeps shutil.which.
_CANDIDATE = r"C:\Program Files\Git\cmd\git.exe"
GIT = _CANDIDATE if os.path.exists(_CANDIDATE) else shutil.which("git")

HUB = "docs/strategy_hub/strategies_hub.json"
FAMILY = [
    HUB,
    "docs/strategy_hub/strategies.html",
    "docs/strategy_hub/strategies.json",
]
REMOTE_STAMP = "2026-12-09T16:30:58+00:00"
STALE_STAMP = "2026-12-09T14:16:30+00:00"


def git(repo, *args):
    return subprocess.run(
        [GIT, "-C", str(repo), *args],
        check=True, text=True, capture_output=True, timeout=60,
    ).stdout.strip()


def hub_doc(stamp, fills):
    return json.dumps(
        {
            "protocol": "strategy-hub/v1",
            "generated_at": stamp,
            "closed_trade_count": fills,
            "strategies": [],
        },
        indent=2,
    ) + "\n"


def write_family(repo, stamp, fills):
    for rel in FAMILY:
        path = Path(repo) / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        if rel.endswith(".json"):
            path.write_text(hub_doc(stamp, fills), encoding="utf-8")
        else:
            path.write_text("<html>%s</html>\n" % stamp, encoding="utf-8")


def run_guard(repo, *extra):
    env = dict(os.environ)
    env["GIT_BIN"] = GIT
    return subprocess.run(
        [sys.executable, str(GUARD), "--repo", str(repo), "--ref", "origin/main", *extra],
        capture_output=True, text=True, timeout=120, env=env,
    )


def seed_remote(tmp_path, stamp=REMOTE_STAMP, fills=106791):
    env = {
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_CONFIG_NOSYSTEM": "1",
    }
    for key, value in env.items():
        os.environ.setdefault(key, value)
    remote = tmp_path / "remote.git"
    seed = tmp_path / "seed"
    git(tmp_path, "init", "--bare", "--initial-branch=main", str(remote))
    git(tmp_path, "clone", remote.as_uri(), str(seed))
    git(seed, "config", "user.name", "Test")
    git(seed, "config", "user.email", "test@example.invalid")
    write_family(seed, stamp, fills)
    git(seed, "add", ".")
    git(seed, "commit", "-m", "remote hub")
    git(seed, "push", "origin", "main")
    worker = tmp_path / "worker"
    git(tmp_path, "clone", remote.as_uri(), str(worker))
    git(worker, "config", "user.name", "Test")
    git(worker, "config", "user.email", "test@example.invalid")
    return worker


def test_stale_hub_is_restored_and_the_commit_amended(tmp_path):
    worker = seed_remote(tmp_path)
    before = git(worker, "rev-parse", "HEAD")

    write_family(worker, STALE_STAMP, 106790)
    git(worker, "add", ".")
    git(worker, "commit", "-m", "stale job")

    result = run_guard(worker)

    assert result.returncode == 0, result.stderr
    assert "STALE" in result.stdout
    assert "restored" in result.stdout
    assert git(worker, "show", "HEAD:" + HUB) == git(worker, "show", "origin/main:" + HUB)
    assert git(worker, "rev-parse", "HEAD") != before
    doc = json.loads(git(worker, "show", "HEAD:" + HUB))
    assert doc["generated_at"] == REMOTE_STAMP
    assert doc["closed_trade_count"] == 106791


def test_newer_hub_is_left_alone(tmp_path):
    worker = seed_remote(tmp_path, stamp=STALE_STAMP, fills=106790)
    write_family(worker, "2026-12-09T17:08:02+00:00", 106792)
    git(worker, "add", ".")
    git(worker, "commit", "-m", "fresh regen")
    head = git(worker, "rev-parse", "HEAD")

    result = run_guard(worker)

    assert result.returncode == 0, result.stderr
    assert "OK local hub" in result.stdout
    assert git(worker, "rev-parse", "HEAD") == head
    assert json.loads(git(worker, "show", "HEAD:" + HUB))["closed_trade_count"] == 106792


def test_check_mode_reports_without_touching(tmp_path):
    worker = seed_remote(tmp_path)
    write_family(worker, STALE_STAMP, 106790)
    git(worker, "add", ".")
    git(worker, "commit", "-m", "stale job")
    head = git(worker, "rev-parse", "HEAD")

    result = run_guard(worker, "--check")

    assert result.returncode == 0, result.stderr
    assert "STALE" in result.stdout and "--check only" in result.stdout
    assert git(worker, "rev-parse", "HEAD") == head


def test_staged_stale_hub_is_restored_without_amending_head(tmp_path):
    """Index-only flows build a tree from the index; HEAD must stay untouched."""
    worker = seed_remote(tmp_path)
    head = git(worker, "rev-parse", "HEAD")

    write_family(worker, STALE_STAMP, 106790)
    git(worker, "add", "--", HUB)

    result = run_guard(worker, "--no-amend")

    assert result.returncode == 0, result.stderr
    assert "STALE" in result.stdout
    assert git(worker, "rev-parse", "HEAD") == head
    assert git(worker, "show", ":" + HUB) == git(worker, "show", "origin/main:" + HUB)


def test_stale_paths_lists_every_family_file(tmp_path):
    worker = seed_remote(tmp_path)
    write_family(worker, STALE_STAMP, 106790)  # on disk only, not committed

    result = run_guard(worker, "--stale-paths")

    assert result.returncode == 0, result.stderr
    listed = [line.strip() for line in result.stdout.splitlines() if line.strip()]
    assert listed == FAMILY


def test_stale_paths_is_empty_when_current(tmp_path):
    worker = seed_remote(tmp_path)
    result = run_guard(worker, "--stale-paths")
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == ""


def test_corrupt_hub_fails_closed(tmp_path):
    worker = seed_remote(tmp_path)
    Path(worker, HUB).write_text("{not json", encoding="utf-8")
    git(worker, "add", ".")
    git(worker, "commit", "-m", "corrupt hub")
    head = git(worker, "rev-parse", "HEAD")

    result = run_guard(worker)

    assert result.returncode == 2
    assert "ERROR" in result.stderr
    assert git(worker, "rev-parse", "HEAD") == head


def test_repo_without_a_hub_is_a_noop(tmp_path):
    remote = tmp_path / "remote.git"
    seed = tmp_path / "seed"
    git(tmp_path, "init", "--bare", "--initial-branch=main", str(remote))
    git(tmp_path, "clone", remote.as_uri(), str(seed))
    git(seed, "config", "user.name", "Test")
    git(seed, "config", "user.email", "test@example.invalid")
    (seed / "README.md").write_text("no hub here\n", encoding="utf-8")
    git(seed, "add", ".")
    git(seed, "commit", "-m", "seed")
    git(seed, "push", "origin", "main")

    result = run_guard(seed)

    assert result.returncode == 0, result.stderr
    assert "nothing to guard" in result.stdout


def test_stale_paths_includes_extra_json_file(tmp_path):
    """A caller-supplied whole-file publisher (e.g. active_picks.json) whose disk
    copy is older than origin's is listed alongside the hub family."""
    worker = seed_remote(tmp_path)
    extra_rel = "alpha_engine/data/active_picks.json"
    extra_file = worker / extra_rel
    extra_file.parent.mkdir(parents=True, exist_ok=True)
    # origin holds the fresh copy of the extra file (same freshness marker keys
    # as active_picks.json: generated_at / as_of / run_ts / last_checked / timestamp)
    extra_file.write_text(
        json.dumps({"last_checked": REMOTE_STAMP, "data": []}), encoding="utf-8"
    )
    git(worker, "add", "--", extra_rel)
    git(worker, "commit", "-m", "origin extra file")
    git(worker, "push", "origin", "main")
    # working copy is stale relative to origin's blob of the same path
    extra_file.write_text(
        json.dumps({"last_checked": STALE_STAMP, "data": []}), encoding="utf-8"
    )
    write_family(worker, REMOTE_STAMP, 106791)  # hub current; only the extra file is stale

    result = run_guard(worker, "--stale-paths", "--json-file", extra_rel)

    assert result.returncode == 0, result.stderr
    listed = {line.strip() for line in result.stdout.splitlines() if line.strip()}
    assert listed == {extra_rel}
    assert "skip %s" % extra_rel in result.stderr

    # A caller-supplied JSON file without a freshness marker is left alone.
    extra_file.write_text(json.dumps({"data": []}), encoding="utf-8")
    result = run_guard(worker, "--stale-paths", "--json-file", extra_rel)
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == ""

    # When the hub is stale too, both the family and the extra file are listed.
    extra_file.write_text(
        json.dumps({"last_checked": STALE_STAMP, "data": []}), encoding="utf-8"
    )
    write_family(worker, STALE_STAMP, 106790)
    result = run_guard(worker, "--stale-paths", "--json-file", extra_rel)

    assert result.returncode == 0, result.stderr
    listed = {line.strip() for line in result.stdout.splitlines() if line.strip()}
    assert listed == set(FAMILY) | {extra_rel}


def test_json_file_that_reverts_rows_is_stale_even_with_an_equal_stamp(tmp_path):
    """Measured 2026-12-24: copy-trader commit 51f8bef9671c overlaid a 36-minute-stale
    active_picks.json, hiding 19 rows another producer had added and resurrecting 26
    it had deleted. Both copies agreed on the newest last_checked, so the marker-max
    comparison passed the reversion; the row set is what reveals it."""
    worker = seed_remote(tmp_path)
    rel = "alpha_engine/data/active_picks.json"
    path = worker / rel
    path.parent.mkdir(parents=True, exist_ok=True)

    fresh = "2026-12-24T21:20:00+00:00"
    old = "2026-12-24T19:03:36+00:00"

    def rows(ids, scanner, stamp):
        return [{"id": i, "scanner": scanner, "last_checked": stamp} for i in ids]

    origin_rows = rows(["ct-%02d" % i for i in range(48)], "copy_trader", fresh) + \
        rows(["tr-%02d" % i for i in range(19)], "trial_runner", fresh)
    path.write_text(json.dumps(origin_rows), encoding="utf-8")
    git(worker, "add", "--", rel)
    git(worker, "commit", "-m", "origin: 93 rows")
    git(worker, "push", "origin", "main")

    # Stale working tree: the 26 deleted ATR rows are back, the 19 new rows absent.
    stale_rows = rows(["ct-%02d" % i for i in range(48)], "copy_trader", fresh) + \
        rows(["atr-%02d" % i for i in range(25)], "atr_percentile_gate_scanner", old) + \
        rows(["atr-25"], "atr_percentile_gate_scanner", "2026-12-24T21:10:00+00:00")
    path.write_text(json.dumps(stale_rows), encoding="utf-8")
    write_family(worker, fresh, 106791)  # hub current: only the extra file reverts

    result = run_guard(worker, "--stale-paths", "--json-file", rel)

    assert result.returncode == 0, result.stderr
    assert rel in result.stdout.split()
    assert "drops 19 row(s)" in result.stderr
    assert "resurrects 26 row(s)" in result.stderr

    # A copy that only ADDS rows (no losses) is a legitimate newer publisher.
    grown = origin_rows + rows(["new-%02d" % i for i in range(5)], "copy_trader", fresh)
    path.write_text(json.dumps(grown), encoding="utf-8")
    result = run_guard(worker, "--stale-paths", "--json-file", rel)
    assert result.returncode == 0, result.stderr
    assert rel not in result.stdout.split()
