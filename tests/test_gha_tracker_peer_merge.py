"""The peer-snapshot merger must be safe to run unattended on a drop box.

Peers drop whatever they have into reports/gha_tracker/share. The merger is the
only thing that writes those rows into the live tracker DB, so the properties
worth testing are the destructive ones: never merge the same file twice, never
import a peer's local log paths, and never report a difference it did not
actually find.
"""

import importlib.util
import sqlite3
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = REPO_ROOT / "tools" / "gha_tracker_peer_merge.py"

SCHEMA = """
CREATE TABLE runs (run_id INTEGER PRIMARY KEY, path TEXT, event TEXT, status TEXT,
 conclusion TEXT, created_at TEXT, head_sha TEXT, attempt INTEGER, duration_s REAL);
CREATE TABLE run_jobs (job_id INTEGER PRIMARY KEY, run_id INTEGER, name TEXT, status TEXT,
 conclusion TEXT, steps_failed INTEGER, masked_step_failures INTEGER, log_path TEXT,
 log_bytes INTEGER, log_truncated INTEGER, steps TEXT, findings TEXT, attempt INTEGER);
CREATE TABLE findings (id INTEGER PRIMARY KEY AUTOINCREMENT, run_id INTEGER, job_id INTEGER,
 workflow TEXT, run_conclusion TEXT, category TEXT, severity TEXT, sample TEXT);
"""


@pytest.fixture(scope="module")
def merger():
    spec = importlib.util.spec_from_file_location("gha_tracker_peer_merge", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def build(path: Path, runs=(), jobs=(), findings=()) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        path.unlink()  # a peer may rewrite the same filename
    cx = sqlite3.connect(path)
    cx.executescript(SCHEMA)
    cx.executemany("INSERT INTO runs VALUES (?,?,?,?,?,?,?,?,?)", runs)
    cx.executemany(
        "INSERT INTO run_jobs (job_id, run_id, name, status, conclusion, steps_failed,"
        " masked_step_failures, log_path, log_bytes, log_truncated, steps, findings,"
        " attempt) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)", jobs)
    cx.executemany(
        "INSERT INTO findings (run_id, job_id, workflow, run_conclusion, category,"
        " severity, sample) VALUES (?,?,?,?,?,?,?)", findings)
    cx.commit()
    cx.close()
    return path


def run_row(run_id, path="wf.yml", conclusion="failure"):
    return (run_id, path, "schedule", "completed", conclusion,
            "2026-12-08T00:00:00Z", "abc123", 1, 12.0)


@pytest.fixture
def env(merger, tmp_path):
    db = build(tmp_path / "main.sqlite3",
               runs=[run_row(1, "a.yml", "success"), run_row(2, "b.yml", "failure")],
               findings=[(1, None, "a.yml", "success", "http_404", "medium", "404 on x")])
    share = tmp_path / "share"
    share.mkdir()
    return {"db": db, "share": share, "state": tmp_path / "state.json",
            "coms": tmp_path / "no-coms", "merger": merger}


def peer(env, name="peer-host-20261208T0200Z.sqlite3",
         runs=None, jobs=(), findings=None):
    return build(
        env["share"] / name,
        runs=runs if runs is not None else [
            run_row(2, "b.yml", "success"),          # disagrees with ours
            run_row(3, "c.yml", "failure"),           # we never saw it
        ],
        jobs=jobs,
        findings=findings if findings is not None else [
            (2, None, "b.yml", "success", "module_not_found", "high", "No module named pandas"),
            (3, None, "c.yml", "failure", "rate_limited", "medium", "429 from api"),
        ])


def run(env, *extra):
    argv = ["--db", str(env["db"]), "--share", str(env["share"]),
            "--state", str(env["state"]), "--coms", str(env["coms"])]
    return _call(env, argv + list(extra))


def _call(env, argv):
    import sys
    old = sys.argv
    sys.argv = ["gha_tracker_peer_merge.py"] + argv
    try:
        return env["merger"].main()
    finally:
        sys.argv = old


def counts(db: Path):
    cx = sqlite3.connect(db)
    try:
        return (cx.execute("SELECT COUNT(*) FROM runs").fetchone()[0],
                cx.execute("SELECT COUNT(*) FROM run_jobs").fetchone()[0],
                cx.execute("SELECT COUNT(*) FROM findings").fetchone()[0])
    finally:
        cx.close()


def test_merges_peer_rows_into_live_db(env):
    peer(env)
    assert counts(env["db"]) == (2, 0, 1)
    assert run(env) == 0
    assert counts(env["db"]) == (3, 0, 3)


def test_second_pass_is_a_no_op(env):
    peer(env)
    run(env)
    after_first = counts(env["db"])
    assert run(env) == 0
    assert counts(env["db"]) == after_first


def test_changed_file_is_merged_again(env):
    """Identity is content, not filename: a peer may rewrite the same path."""
    path = peer(env)
    run(env)
    build(path, runs=[run_row(4, "d.yml", "success")],
          findings=[(4, None, "d.yml", "success", "timeout", "medium", "job timed out")])
    assert run(env) == 0
    assert counts(env["db"])[0] == 4


def test_peer_log_paths_are_not_imported(env):
    """A peer's absolute log path points at a file this host cannot read."""
    peer(env, jobs=[(9001, 3, "build", "completed", "failure", 1, 0,
                     "/home/peer/only/here.log.gz", 100, 0, "[]", "{}", 1)])
    run(env)
    cx = sqlite3.connect(env["db"])
    try:
        assert cx.execute("SELECT log_path FROM run_jobs WHERE job_id=9001").fetchone()[0] is None
    finally:
        cx.close()


def test_local_log_path_survives_a_merge_of_the_same_job(env):
    """The merge must not blank a pointer to a log file that is on this disk.

    INSERT OR REPLACE deletes the local row before inserting the peer's copy,
    which carries log_path NULL. Measured on gx10-c9b9: 0 of 4203 job rows
    pointed at 3317 .log.gz files that existed, so the health review called
    captured workflows NO-LOG. Only a merge of an *existing* local job can
    catch that - test_peer_log_paths_are_not_imported only covers a new row.
    """
    cx = sqlite3.connect(env["db"])
    cx.execute("INSERT INTO run_jobs (job_id, run_id, name, status, conclusion,"
               " steps_failed, masked_step_failures, log_path, log_bytes,"
               " log_truncated, steps, findings, attempt)"
               " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
               (9001, 2, "build", "completed", "failure", 0, 0,
                "reports/gha_tracker/logs/2/9001.log.gz", 2048, 0, "[]", "{}", 1))
    cx.commit()
    cx.close()

    peer(env, jobs=[(9001, 2, "build", "completed", "failure", 1, 0,
                     None, 4096, 1, "[]", "{}", 1)])
    run(env)

    cx = sqlite3.connect(env["db"])
    try:
        # The local pointer and the local facts about that file are untouched.
        assert cx.execute("SELECT log_path, log_bytes, log_truncated"
                          " FROM run_jobs WHERE job_id=9001").fetchone() == (
            "reports/gha_tracker/logs/2/9001.log.gz", 2048, 0)
        # The peer-owned columns did refresh.
        assert cx.execute("SELECT steps_failed FROM run_jobs"
                          " WHERE job_id=9001").fetchone()[0] == 1
    finally:
        cx.close()


def test_merge_does_not_blank_every_pointer_at_once(env):
    """Regression shape: N logged jobs, all shared with a peer, all stay logged."""
    cx = sqlite3.connect(env["db"])
    cx.executemany("INSERT INTO run_jobs (job_id, run_id, name, status, conclusion,"
                   " steps_failed, masked_step_failures, log_path, log_bytes,"
                   " log_truncated, steps, findings, attempt)"
                   " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                   [(9000 + i, 2, f"job{i}", "completed", "failure", 0, 0,
                     f"reports/gha_tracker/logs/2/{9000 + i}.log.gz", 1000, 0,
                     "[]", "{}", 1) for i in range(5)])
    cx.commit()
    cx.close()

    peer(env, jobs=[(9000 + i, 2, f"job{i}", "completed", "failure", 0, 0,
                     None, 1000, 0, "[]", "{}", 1) for i in range(5)])
    run(env)

    cx = sqlite3.connect(env["db"])
    try:
        with_logs = cx.execute(
            "SELECT COUNT(*) FROM run_jobs WHERE log_path IS NOT NULL"
            " AND job_id >= 9000").fetchone()[0]
    finally:
        cx.close()
    assert with_logs == 5


def test_once_flag_is_accepted(env):
    """`--once` is documented in the module header; argparse must accept it."""
    peer(env)
    assert run(env, "--once") == 0
    assert counts(env["db"])[0] == 3


def test_dry_run_changes_nothing(env):
    peer(env)
    before = counts(env["db"])
    assert run(env, "--dry-run") == 0
    assert counts(env["db"]) == before
    assert not env["state"].exists() or "peer" not in env["state"].read_text()


def test_cross_compare_reports_missing_keys_and_conflicts(env):
    """The anti-join must be correlated: 2 missing keys, not 0."""
    peer(env)
    ci = _capture(env)
    cmp = ci["cross_compare"]
    assert cmp["peer_runs"] == 1
    assert cmp["peer_finding_keys"] == 2
    assert dict(cmp["peer_findings_by_category"]) == {"module_not_found": 1, "rate_limited": 1}
    assert [c[0] for c in cmp["conclusion_conflicts"]] == [2]


def test_non_tracker_file_is_skipped_not_fatal(env):
    junk = env["share"] / "not-a-db.sqlite3"
    junk.write_text("this is not sqlite", encoding="utf-8")
    assert run(env) == 0
    assert counts(env["db"]) == (2, 0, 1)
    assert "skipped" in env["state"].read_text()


def test_own_snapshots_are_ignored_by_default(env):
    import socket
    own = peer(env, name=f"buffy-{socket.gethostname()}-20261208T0200Z.sqlite3")
    assert own.exists()
    assert run(env) == 0
    assert counts(env["db"]) == (2, 0, 1)
    assert run(env, "--include-own") == 0
    assert counts(env["db"])[0] == 3


def _capture(env):
    """Run the merge and read the numbers back out of the report it posts."""
    captured = {}
    original = env["merger"].post_coms

    def fake_post(body, slug, coms):
        captured["body"] = body
        return "captured"

    env["merger"].post_coms = fake_post
    try:
        run(env)
    finally:
        env["merger"].post_coms = original
    return {"cross_compare": _parse_report(captured["body"])}


def _parse_report(body):
    """Read the numbers back out of the rendered report text."""
    import re
    def num(label):
        return int(re.search(label + r":\s+(\d+)", body).group(1))
    cats = {}
    for line in body.splitlines():
        m = re.match(r"\s+(\w+)\s+(\d+)$", line)
        if m and "by category" not in line:
            cats[m.group(1)] = int(m.group(2))
    conflicts = [int(x) for x in re.findall(r"^\s+(\d+) \S+: mine=", body, re.M)]
    return {
        "peer_runs": num("runs only in the snapshot"),
        "peer_jobs": num("jobs only in the snapshot"),
        "peer_finding_keys": num("finding keys the snapshot had that I did not"),
        "peer_findings_by_category": sorted(cats.items()),
        "conclusion_conflicts": [(c,) for c in conflicts],
    }
