#!/usr/bin/env python3
"""Second passes must not re-download logs that are already stored.

The original collector re-fetched the jobs page and the log zip for every run in
the window on every pass: ~2,071 API calls per full pass, most of them producing
byte-identical rows. These tests pin the cache gate, including the case that a
naive run_id-keyed cache gets wrong - a rerun keeps `run_id` and bumps
`run_attempt`, so it must be collected again.
"""

from __future__ import annotations

import gzip
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tools.gha_job_tracker import Store, run_is_fresh, track_workflow  # noqa: E402
from tools import gha_job_tracker  # noqa: E402

WORKFLOW = ".github/workflows/probe.yml"


@pytest.fixture(autouse=True)
def isolated_log_root(tmp_path, monkeypatch):
    monkeypatch.setattr(gha_job_tracker, "ROOT", tmp_path)


class FakeApi:
    """Counts calls; returns metadata shaped like the real endpoints."""

    def __init__(self, run_attempt: int = 1, status: str = "completed"):
        self.calls: list[str] = []
        self.run_attempt = run_attempt
        self.status = status

    def get(self, path: str):
        self.calls.append(path)
        if "/workflows/" in path and path.endswith("/runs?per_page=2"):
            return {"workflow_runs": [{
                "id": 100, "event": "schedule", "status": self.status,
                "conclusion": "success" if self.status == "completed" else None,
                "created_at": "2026-12-08T10:00:00Z", "head_sha": "abc123",
                "run_attempt": self.run_attempt,
            }]}
        if "/jobs?" in path:
            return {"jobs": [{
                "id": 500, "name": "job", "status": "completed",
                "conclusion": "success", "run_attempt": self.run_attempt,
                "steps": [{"name": "s", "conclusion": "success"}],
            }]}
        return None

    def get_raw(self, path: str):
        self.calls.append(path)
        return None  # no zip: extract_logs returns early, which is what we count


def _store(tmp_path: Path) -> Store:
    return Store(tmp_path / "t.sqlite3")


def _seed(store: Store, *, attempt: int = 1, status: str = "completed",
          log_path: str | None = "logs/100/500.log.gz") -> None:
    if log_path is not None:
        path = gha_job_tracker.ROOT / log_path
        path.parent.mkdir(parents=True, exist_ok=True)
        with gzip.open(path, "wb") as stream:
            stream.write(b"2026-12-08T10:00:00Z job completed\n")
    store.w(
        "INSERT OR REPLACE INTO runs (run_id, path, event, status, conclusion,"
        " created_at, head_sha, attempt, duration_s) VALUES (?,?,?,?,?,?,?,?,?)",
        (100, WORKFLOW, "schedule", status, "success" if status == "completed" else None,
         "2026-12-08T10:00:00Z", "abc123", attempt, 60),
    )
    store.w(
        "INSERT OR REPLACE INTO run_jobs (job_id, run_id, name, status, conclusion,"
        " steps_failed, attempt, steps, log_path) VALUES (?,?,?,?,?,?,?,?,?)",
        (500, 100, "job", "completed", "success", 0, attempt, "[]", log_path),
    )


def test_unknown_run_is_not_fresh(tmp_path):
    store = _store(tmp_path)
    assert run_is_fresh(store, 100, 1) is False


def test_completed_run_with_every_log_is_fresh(tmp_path):
    store = _store(tmp_path)
    _seed(store)
    assert run_is_fresh(store, 100, 1) is True


def test_rerun_on_new_attempt_is_not_fresh(tmp_path):
    store = _store(tmp_path)
    _seed(store, attempt=1)
    # Same run_id, new attempt: the new attempt produces new logs.
    assert run_is_fresh(store, 100, 2) is False


def test_run_missing_one_job_log_is_not_fresh(tmp_path):
    store = _store(tmp_path)
    _seed(store, log_path=None)
    assert run_is_fresh(store, 100, 1) is False


def test_in_progress_run_is_not_fresh(tmp_path):
    store = _store(tmp_path)
    _seed(store, status="in_progress")
    assert run_is_fresh(store, 100, 1) is False


def test_second_pass_makes_one_call_and_downloads_nothing(tmp_path):
    store = _store(tmp_path)
    _seed(store)
    api = FakeApi(run_attempt=1)
    _, recorded = track_workflow(api, store, {"path": WORKFLOW}, 2, tmp_path / "logs")
    assert recorded == 1
    # Only the run listing; no jobs page, no log zip.
    assert len(api.calls) == 1
    assert not any("/jobs?" in c for c in api.calls)
    assert not any(c.endswith("/logs") for c in api.calls)


def test_rerun_is_collected_again(tmp_path):
    store = _store(tmp_path)
    _seed(store, attempt=1)
    api = FakeApi(run_attempt=2)
    track_workflow(api, store, {"path": WORKFLOW}, 2, tmp_path / "logs")
    assert any("/jobs?" in c for c in api.calls)
    assert any(c.endswith("/logs") for c in api.calls)


def test_force_refetches_a_fresh_run(tmp_path):
    store = _store(tmp_path)
    _seed(store)
    api = FakeApi(run_attempt=1)
    track_workflow(api, store, {"path": WORKFLOW}, 2, tmp_path / "logs",
                   args_force=True)
    assert any("/jobs?" in c for c in api.calls)
    assert any(c.endswith("/logs") for c in api.calls)


def test_in_progress_run_records_jobs_but_downloads_no_log(tmp_path):
    store = _store(tmp_path)
    api = FakeApi(run_attempt=1, status="in_progress")
    track_workflow(api, store, {"path": WORKFLOW}, 2, tmp_path / "logs")
    assert any("/jobs?" in c for c in api.calls)
    assert not any(c.endswith("/logs") for c in api.calls)


def test_preamble_only_log_with_steps_is_not_fresh(tmp_path):
    store = _store(tmp_path)
    _seed(store)
    store.w(
        "UPDATE run_jobs SET log_bytes=?, steps=? WHERE job_id=?",
        (609, '[{"name":"Run","conclusion":"success"}]', 500),
    )
    assert run_is_fresh(store, 100, 1) is False


def test_extract_logs_uses_toplevel_when_dir_has_only_system_txt(tmp_path):
    import io
    import zipfile
    from tools.gha_job_tracker import extract_logs

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("track/system.txt", "Waiting for a runner to pick up this job...\n")
        zf.writestr("0_track.txt", "Step 1 output\n" + ("x" * 2048) + "\n")

    class ZipApi:
        def get_raw(self, path: str):
            return buf.getvalue()

    store = _store(tmp_path)
    _seed(store, log_path=None)
    store.w("UPDATE run_jobs SET name='track' WHERE job_id=500")
    extract_logs(
        ZipApi(), 100,
        [{"id": 500, "name": "track", "conclusion": "success", "run_attempt": 1, "steps": []}],
        tmp_path / "logs", store, WORKFLOW, "success",
    )
    row = store.q("SELECT log_bytes FROM run_jobs WHERE job_id=500")[0]
    assert row[0] > 2000


def test_deleted_log_is_not_fresh_and_is_collected_again(tmp_path):
    store = _store(tmp_path)
    _seed(store)
    (tmp_path / "logs/100/500.log.gz").unlink()
    assert run_is_fresh(store, 100, 1) is False
    api = FakeApi()
    track_workflow(api, store, {"path": WORKFLOW}, 2, tmp_path / "logs")
    assert any("/jobs?" in call for call in api.calls)
    assert any(call.endswith("/logs") for call in api.calls)


@pytest.mark.parametrize("content", [b"", b"not a gzip archive"])
def test_empty_or_invalid_log_is_not_fresh(tmp_path, content):
    store = _store(tmp_path)
    _seed(store)
    (tmp_path / "logs/100/500.log.gz").write_bytes(content)
    assert run_is_fresh(store, 100, 1) is False


def test_gzip_with_no_log_text_is_not_fresh(tmp_path):
    store = _store(tmp_path)
    _seed(store)
    with gzip.open(tmp_path / "logs/100/500.log.gz", "wb") as stream:
        stream.write(b"")
    assert run_is_fresh(store, 100, 1) is False


def test_truncated_log_flag_prevents_cache_hit(tmp_path):
    store = _store(tmp_path)
    _seed(store)
    store.w("UPDATE run_jobs SET log_truncated=1 WHERE job_id=500")
    assert run_is_fresh(store, 100, 1) is False


@pytest.mark.parametrize("damage", ["crc", "footer"])
def test_corruption_after_first_chunk_is_not_fresh(tmp_path, damage):
    store = _store(tmp_path)
    _seed(store)
    path = tmp_path / "logs/100/500.log.gz"
    with gzip.open(path, "wb") as stream:
        stream.write(b"runner output\n" * 100_000)
    data = bytearray(path.read_bytes())
    if damage == "crc":
        data[-8] ^= 1
    else:
        del data[-3:]
    path.write_bytes(data)
    assert run_is_fresh(store, 100, 1) is False


def test_absolute_log_path_is_supported(tmp_path):
    store = _store(tmp_path)
    _seed(store, log_path=str(tmp_path / "external/500.log.gz"))
    assert run_is_fresh(store, 100, 1) is True
