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


def _load_guard():
    """Import tools/hub_vintage_guard.py as a module for unit-level checks."""
    import importlib.util

    spec = importlib.util.spec_from_file_location("hub_vintage_guard_under_test", GUARD)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_unidentified_rows_do_not_disable_the_row_set_check(tmp_path):
    """Issue #2745 defect 1: real atr_percentile_gate_scanner rows
    (alpha_engine/proven_edge_strategies.py) carry only
    `symbol`/`strategy`/`source_system`/`entry_price`/`direction` - no
    id/ticker/date. _row_keys() used to return None for the whole file as soon as
    one such row existed, making the row-set check a no-op on real
    active_picks.json (4/52 such rows at PR #2742 head, 26/93 at incident
    51f8bef9671c)."""
    guard = _load_guard()
    atr_only = json.dumps([{"symbol": "ETHUSDT", "strategy": "atr_percentile_gate_scanner"}])
    keys = guard._row_keys(atr_only)
    assert keys is not None and len(keys) == 1

    fresh = "2026-12-24T21:20:00+00:00"
    old = "2026-12-24T19:03:36+00:00"

    # origin: 48 id rows + 19 id rows another producer added; no ATR rows
    origin_rows = [{"id": "ct-%02d" % i, "last_checked": fresh} for i in range(48)] + \
        [{"id": "tr-%02d" % i, "last_checked": fresh} for i in range(19)]
    # stale overlay: same 48 id rows, 26 ATR rows with NO id key, 19 new rows absent
    atr_rows = [
        {
            "symbol": "SYM%02d" % i,
            "strategy": "atr_percentile_gate_scanner",
            "source_system": "proven_edge",
            "direction": "BUY",
            "entry_price": 100.0 + i,
            "last_checked": old,
        }
        for i in range(26)
    ]
    stale_rows = [{"id": "ct-%02d" % i, "last_checked": fresh} for i in range(48)] + atr_rows
    verdict = guard.row_set_reversion(json.dumps(stale_rows), json.dumps(origin_rows))
    assert verdict is not None
    assert verdict[0] == 19, verdict

    # On a real repo: origin has the 67-row copy, the worker's disk the 74-row one.
    worker = seed_remote(tmp_path)
    rel = "alpha_engine/data/active_picks.json"
    path = worker / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(origin_rows), encoding="utf-8")
    git(worker, "add", "--", rel)
    git(worker, "commit", "-m", "origin: rows + added rows")
    git(worker, "push", "origin", "main")
    path.write_text(json.dumps(stale_rows), encoding="utf-8")
    write_family(worker, fresh, 106791)  # hub current: only the extra file reverts

    result = run_guard(worker, "--stale-paths", "--json-file", rel)

    assert result.returncode == 0, result.stderr
    assert rel in result.stdout.split()
    assert "drops 19 row(s)" in result.stderr


def test_pruning_expired_rows_is_not_a_reversion(tmp_path):
    """Issue #2745 defect 2: a publisher that prunes expired rows
    (active_picks_store.merge_write prune_expired=True, copy-trader-intelligence.yml
    Step 3) must not be refused as if it dropped live rows. The pruner
    (alpha_engine.prune_active_picks.is_expired) is the single source of truth."""
    guard = _load_guard()
    expired_row = {
        "id": "ml_enhanced_BNBUSDT_15m_B_lightgbm::BNBUSDT::2026-07-11",
        "last_checked": "2026-12-25T02:00:00+00:00",
        "expires_at": "2026-07-11T11:54:49+00:00",
    }
    fresh_row = {"id": "fresh_one", "last_checked": "2026-12-25T02:00:00+00:00"}
    remote = json.dumps([expired_row, fresh_row])
    local = json.dumps([fresh_row])
    assert guard.row_set_reversion(local, remote) is None

    # A prune plus one new fresh row is also fine.
    added = {"id": "new_one", "last_checked": "2026-12-25T02:55:00+00:00"}
    assert guard.row_set_reversion(json.dumps([fresh_row, added]), remote) is None

    # But dropping a live row that is newer than everything the local copy
    # carries alongside the prune is still a reversion.
    live_row = {"id": "live_one", "last_checked": "2026-12-25T02:58:00+00:00"}
    verdict = guard.row_set_reversion(
        json.dumps([fresh_row, added]), json.dumps([expired_row, fresh_row, live_row])
    )
    assert verdict is not None and verdict[0] == 1, verdict

    # Same via the CLI on a real repo: origin holds the expired row, disk pruned it.
    worker = seed_remote(tmp_path)
    rel = "alpha_engine/data/active_picks.json"
    path = worker / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(remote, encoding="utf-8")
    git(worker, "add", "--", rel)
    git(worker, "commit", "-m", "origin: row with expired pick")
    git(worker, "push", "origin", "main")
    path.write_text(local, encoding="utf-8")
    write_family(worker, "2026-12-25T02:00:00+00:00", 106791)
    result = run_guard(worker, "--stale-paths", "--json-file", rel)
    assert result.returncode == 0, result.stderr
    assert rel not in result.stdout.split()


def test_null_or_empty_id_falls_back_to_composite_not_the_string_none():
    """Issue #2745 smaller finding: id present but null/empty used to become the
    identity "None"/"", collapsing every such row into one key."""
    guard = _load_guard()
    stamp = "2026-12-25T02:00:00+00:00"
    rows = [
        {"id": None, "symbol": "AAA", "strategy": "s1", "entry_price": 1.0, "last_checked": stamp},
        {"id": None, "symbol": "BBB", "strategy": "s1", "entry_price": 2.0, "last_checked": stamp},
        {"id": "real", "symbol": "CCC", "strategy": "s1", "entry_price": 3.0, "last_checked": stamp},
    ]
    keys = guard._row_keys(json.dumps(rows))
    assert keys is not None and len(keys) == 3
    assert "None" not in keys and "" not in keys

    # Dropping one of the two null-id rows is still detected.
    verdict = guard.row_set_reversion(json.dumps(rows[1:]), json.dumps(rows))
    assert verdict is not None and verdict[0] == 1, verdict


def test_ticker_date_composite_does_not_collide_across_strategies():
    """Issue #2745 smaller finding: two strategies sharing ticker+date used to
    collapse to one identity; null ticker/date used to become "None|None"."""
    guard = _load_guard()
    remote = [
        {"ticker": "AAPL", "date": "2026-12-24", "strategy": "momentum", "last_checked": "2026-12-25T02:00:00Z"},
        {"ticker": "AAPL", "date": "2026-12-24", "strategy": "mean_reversion", "last_checked": "2026-12-25T02:00:00Z"},
    ]
    keys = guard._row_keys(json.dumps(remote))
    assert keys is not None and len(keys) == 2
    verdict = guard.row_set_reversion(json.dumps(remote[:1]), json.dumps(remote))
    assert verdict is not None and verdict[0] == 1, verdict

    nulls = [
        {"ticker": None, "date": None, "strategy": "a", "last_checked": "2026-12-25T02:00:00Z"},
        {"ticker": None, "date": None, "strategy": "b", "last_checked": "2026-12-25T02:00:00Z"},
    ]
    null_keys = guard._row_keys(json.dumps(nulls))
    assert null_keys is not None and len(null_keys) == 2
    assert not any("None" in "|".join(map(str, k)) for k in null_keys)


def test_created_at_and_timestamp_rows_are_dated_and_judged(tmp_path):
    """Issue #2745 smaller findings: rows carrying only created_at/timestamp used
    to get stamp None, so they were never counted as resurrected; a file with no
    MARKER_KEYS value also skipped the row-set check entirely."""
    guard = _load_guard()
    local_row = {"id": "origin_only", "last_checked": "2026-12-25T02:00:00+00:00"}
    # locally-added old row stamped ONLY via created_at
    old_row = {"id": "old_row", "created_at": "2026-12-24T18:00:00+00:00"}
    verdict = guard.row_set_reversion(
        json.dumps([local_row, old_row]), json.dumps([local_row])
    )
    assert verdict is None  # add-only, nothing dropped
    # drop a live origin row stamped after local's newest -> reversion; old_row counts
    dropped_row = {"id": "dropped_row", "last_checked": "2026-12-25T02:30:00+00:00"}
    verdict = guard.row_set_reversion(
        json.dumps([local_row, old_row]), json.dumps([local_row, dropped_row])
    )
    assert verdict == (1, 1), verdict

    # marker-less file reaches the row-set check through stale_json_paths.
    rel = "alpha_engine/data/active_picks.json"
    remote_rows = [local_row, dropped_row]
    worker = seed_remote(tmp_path)
    path = worker / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(remote_rows), encoding="utf-8")
    git(worker, "add", "--", rel)
    git(worker, "commit", "-m", "origin: marker-less rows")
    git(worker, "push", "origin", "main")
    path.write_text(json.dumps([local_row, old_row]), encoding="utf-8")
    write_family(worker, "2026-12-25T02:00:00+00:00", 106791)

    result = run_guard(worker, "--stale-paths", "--json-file", rel)

    assert result.returncode == 0, result.stderr
    assert rel in result.stdout.split()
