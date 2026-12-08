"""Run-level findings must be written once per run, not once per collection.

A `flaky_retry_pass` finding belongs to the run, not to a job, so it is stored
with `job_id IS NULL`. Nothing guarded that insert, and the job-scoped cleanup
in `extract_logs` deletes only `WHERE job_id=?`, which never matches a NULL
job_id - so every collection pass appended an identical row. Three passes over
the same run meant three rows and a 3x overstatement of that category, which
then leaked into the per-category report and into any peer cross-compare.
"""

import importlib.util
import sqlite3
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = REPO_ROOT / "tools" / "gha_job_tracker.py"


@pytest.fixture(scope="module")
def tracker():
    spec = importlib.util.spec_from_file_location("gha_job_tracker", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def store(tracker, tmp_path):
    return tracker.Store(tmp_path / "tracker.sqlite3")


def _insert(store, run_id, job_id, category, sample):
    store.w(
        "INSERT INTO findings (run_id, job_id, workflow, run_conclusion,"
        " category, severity, sample) VALUES (?,?,?,?,?,?,?)",
        (run_id, job_id, "wf.yml", "success", category, "medium", sample))


def _legacy_rows(tracker, path, rows):
    """Build a DB the way an older collector left it: duplicates, no index."""
    cx = sqlite3.connect(path)
    cx.executescript(tracker.SCHEMA)
    cx.executemany(
        "INSERT INTO findings (run_id, job_id, workflow, run_conclusion,"
        " category, severity, sample) VALUES (?,?,?,?,?,?,?)", rows)
    cx.commit()
    cx.close()


def test_dedupe_collapses_identical_run_level_rows(tracker, tmp_path):
    """Three collection passes over one run leave three rows; dedupe keeps one."""
    path = tmp_path / "legacy.sqlite3"
    row = (111, None, "wf.yml", "success", "flaky_retry_pass", "medium",
           "attempts {'1': 1, '2': 0}")
    _legacy_rows(tracker, path, [row, row, row])

    store = tracker.Store(path)
    assert store.q("SELECT COUNT(*) FROM findings")[0][0] == 1
    assert store.dedupe_findings() == 0


def test_dedupe_is_idempotent(tracker, tmp_path):
    path = tmp_path / "legacy2.sqlite3"
    row = (222, None, "wf.yml", "success", "flaky_retry_pass", "medium", "same")
    _legacy_rows(tracker, path, [row, row])

    store = tracker.Store(path)
    assert store.q("SELECT COUNT(*) FROM findings")[0][0] == 1
    assert store.dedupe_findings() == 0


def test_dedupe_keeps_distinct_samples_and_jobs(store):
    """Only byte-identical repeats collapse; different evidence must survive."""
    _insert(store, 333, None, "flaky_retry_pass", "attempts {'1': 1, '2': 0}")
    _insert(store, 333, None, "flaky_retry_pass", "attempts {'1': 1, '2': 1, '3': 0}")
    # Two different jobs in one run can legitimately hit the same 404.
    _insert(store, 333, 9001, "http_404", "same url")
    _insert(store, 333, 9002, "http_404", "same url")

    store.dedupe_findings()
    assert store.q("SELECT COUNT(*) FROM findings")[0][0] == 4


def test_run_level_insert_is_guarded(store, tracker):
    """Writing the same run-level finding twice must not create a second row."""
    for _ in range(3):
        tracker.record_run_level_finding(
            store, 444, "wf.yml", "success", "flaky_retry_pass", "medium", "same")
    assert store.q("SELECT COUNT(*) FROM findings")[0][0] == 1


def test_unique_index_blocks_bare_duplicate_insert(store):
    """Even a raw INSERT (not via the helper) cannot duplicate a run-level row."""
    store.w(
        "INSERT INTO findings (run_id, job_id, workflow, run_conclusion,"
        " category, severity, sample) VALUES (555,NULL,'wf.yml','success',"
        " 'flaky_retry_pass','medium','same')")
    with pytest.raises(sqlite3.IntegrityError):
        store.w(
            "INSERT INTO findings (run_id, job_id, workflow, run_conclusion,"
            " category, severity, sample) VALUES (555,NULL,'wf.yml','success',"
            " 'flaky_retry_pass','medium','same')")


def test_unique_index_does_not_block_job_scoped_rows(store):
    """The unique index is partial: job-scoped rows stay insertable per job."""
    for job_id in (7001, 7002):
        _insert(store, 666, job_id, "http_404", "same url")
    assert store.q("SELECT COUNT(*) FROM findings")[0][0] == 2
