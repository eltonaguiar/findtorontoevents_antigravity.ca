#!/usr/bin/env python3
"""A workflow YAML edit must re-mine that workflow's findings, and only those.

Findings here are mined from run log text, so a YAML edit does not change what
the patterns match. What it changes is whether the finding still describes the
job graph that runs today. These tests pin the detector (sha256 of the file
bytes), the scoping (one changed file must not re-mine the other 400), and the
provenance stamp, which is what makes "this finding predates the fix" answerable.
"""

from __future__ import annotations

import gzip
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import tools.gha_job_tracker as T  # noqa: E402

YML_A = ".github/workflows/alpha.yml"
YML_B = ".github/workflows/beta.yml"
LOG_TEXT = "2026-12-08T10:00:00Z ModuleNotFoundError: No module named 'fredapi'\n"


def _workflow_dir(tmp_path: Path) -> Path:
    d = tmp_path / "workflows"
    d.mkdir()
    (d / "alpha.yml").write_text("name: alpha\njobs:\n  a:\n    steps: []\n")
    (d / "beta.yml").write_text("name: beta\njobs:\n  b:\n    steps: []\n")
    return d


def _seed_job(store: T.Store, tmp_path: Path, job_id: int, run_id: int,
              workflow: str, yaml_sha: str | None) -> None:
    log = tmp_path / "logs" / str(run_id) / f"{job_id}.log.gz"
    log.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(log, "wt", encoding="utf-8") as fh:
        fh.write(LOG_TEXT)
    store.w("INSERT OR REPLACE INTO runs (run_id, path, status, conclusion)"
            " VALUES (?,?,?,?)", (run_id, workflow, "completed", "success"))
    store.w("INSERT OR REPLACE INTO run_jobs (job_id, run_id, name, log_path)"
            " VALUES (?,?,?,?)", (job_id, run_id, "job", str(log)))
    store.w("INSERT INTO findings (run_id, job_id, workflow, run_conclusion,"
            " category, severity, sample, yaml_sha) VALUES (?,?,?,?,?,?,?,?)",
            (run_id, job_id, workflow, "success", "module_not_found", "high",
             "old sample line", yaml_sha))


def _stale_paths(store: T.Store) -> list[str]:
    return [r[0] for r in store.q(
        "SELECT DISTINCT f.workflow FROM findings f JOIN workflows w"
        " ON w.path = f.workflow"
        " WHERE f.yaml_sha IS NOT NULL AND w.yaml_sha IS NOT NULL"
        " AND f.yaml_sha != w.yaml_sha")]


def test_hash_changes_only_when_bytes_change(tmp_path, monkeypatch):
    d = _workflow_dir(tmp_path)
    monkeypatch.setattr(T, "WORKFLOW_DIR", d)
    first = T.yaml_hashes()
    assert first == T.yaml_hashes()
    (d / "alpha.yml").write_text("name: alpha\njobs:\n  a:\n    steps: []\n\n")
    assert T.yaml_hashes()[YML_A] != first[YML_A]
    assert T.yaml_hashes()[YML_B] == first[YML_B]


def test_new_workflow_is_not_a_change(tmp_path, monkeypatch):
    d = _workflow_dir(tmp_path)
    monkeypatch.setattr(T, "WORKFLOW_DIR", d)
    store = T.Store(tmp_path / "t.sqlite3")
    # Nothing stored yet: no finding was ever mined under an older version.
    assert T.changed_workflow_files(store, T.yaml_hashes()) == []


def test_edit_is_detected_and_upsert_records_the_new_hash(tmp_path, monkeypatch):
    d = _workflow_dir(tmp_path)
    monkeypatch.setattr(T, "WORKFLOW_DIR", d)
    store = T.Store(tmp_path / "t.sqlite3")

    _, changed = T.refresh_workflow_rows(store)
    assert changed == []                      # first sighting seeds the hashes

    (d / "alpha.yml").write_text("name: alpha\njobs:\n  a:\n    steps: []\n# edit\n")
    _, changed = T.refresh_workflow_rows(store)
    assert changed == [YML_A]

    # The hash was updated, so a second pass sees no change (idempotent).
    _, changed = T.refresh_workflow_rows(store)
    assert changed == []


def test_remine_is_scoped_to_the_changed_workflow(tmp_path, monkeypatch):
    d = _workflow_dir(tmp_path)
    monkeypatch.setattr(T, "WORKFLOW_DIR", d)
    store = T.Store(tmp_path / "t.sqlite3")
    T.refresh_workflow_rows(store)
    sha_a = T._workflow_sha(store, YML_A)
    sha_b = T._workflow_sha(store, YML_B)

    _seed_job(store, tmp_path, 500, 100, YML_A, sha_a)
    _seed_job(store, tmp_path, 501, 101, YML_B, sha_b)
    beta_before = store.q("SELECT id, sample, yaml_sha FROM findings WHERE job_id=501")

    (d / "alpha.yml").write_text("name: alpha\njobs:\n  a:\n    steps: []\n# edit\n")
    _, changed = T.refresh_workflow_rows(store)
    assert changed == [YML_A]

    jobs, findings = T.remine_workflows(store, changed)
    assert jobs == 1
    assert findings == 1                     # one module_not_found line in alpha's log

    # beta's rows are byte-identical, including their row ids: not re-mined.
    assert store.q("SELECT id, sample, yaml_sha FROM findings WHERE job_id=501") == beta_before
    # alpha's row now carries the new sample text and the new hash.
    row = store.q("SELECT sample, yaml_sha FROM findings WHERE job_id=500")[0]
    assert "fredapi" in row[0]
    assert row[1] == T._workflow_sha(store, YML_A) != sha_a


def test_stale_findings_are_visible_until_remined(tmp_path, monkeypatch):
    d = _workflow_dir(tmp_path)
    monkeypatch.setattr(T, "WORKFLOW_DIR", d)
    store = T.Store(tmp_path / "t.sqlite3")
    T.refresh_workflow_rows(store)
    old_sha = T._workflow_sha(store, YML_A)
    _seed_job(store, tmp_path, 500, 100, YML_A, old_sha)
    assert _stale_paths(store) == []

    (d / "alpha.yml").write_text("name: alpha\njobs:\n  a:\n    steps: []\n# edit\n")
    _, changed = T.refresh_workflow_rows(store)
    # The file changed but the finding has not been re-mined yet: reportable.
    assert _stale_paths(store) == [YML_A]

    T.remine_workflows(store, changed)
    assert _stale_paths(store) == []


def test_relative_log_path_resolves_against_logs_dir(tmp_path):
    logs = tmp_path / "logs"
    target = logs / "100" / "500.log.gz"
    target.parent.mkdir(parents=True)
    with gzip.open(target, "wt", encoding="utf-8") as fh:
        fh.write(LOG_TEXT)
    # A row written from another checkout; ROOT here is this worktree.
    assert T.log_file_path("reports/gha_tracker/logs/100/500.log.gz", logs) == target
    # Absolute rows are untouched.
    assert T.log_file_path(str(target), logs) == target


def test_remine_reads_relative_rows_from_logs_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(T, "WORKFLOW_DIR", _workflow_dir(tmp_path))
    store = T.Store(tmp_path / "t.sqlite3")
    T.refresh_workflow_rows(store)
    logs = tmp_path / "elsewhere" / "logs"
    store.w("INSERT INTO runs (run_id, path, status, conclusion) VALUES (?,?,?,?)",
            (100, YML_A, "completed", "success"))
    store.w("INSERT INTO run_jobs (job_id, run_id, name, log_path) VALUES (?,?,?,?)",
            (500, 100, "job", "reports/gha_tracker/logs/100/500.log.gz"))
    (logs / "100").mkdir(parents=True)
    with gzip.open(logs / "100" / "500.log.gz", "wt", encoding="utf-8") as fh:
        fh.write(LOG_TEXT)
    store.w("INSERT INTO findings (run_id, job_id, workflow, run_conclusion,"
            " category, severity, sample) VALUES (?,?,?,?,?,?,?)",
            (100, 500, YML_A, "success", "module_not_found", "high", "stale line"))

    T.remine(store, logs)  # not ROOT: that worktree has no such file

    rows = store.q("SELECT sample, yaml_sha FROM findings WHERE job_id=500")
    assert len(rows) == 1 and "fredapi" in rows[0][0]
    assert rows[0][1] == T._workflow_sha(store, YML_A)


def test_missing_log_keeps_existing_findings(tmp_path, monkeypatch):
    monkeypatch.setattr(T, "WORKFLOW_DIR", _workflow_dir(tmp_path))
    store = T.Store(tmp_path / "t.sqlite3")
    T.refresh_workflow_rows(store)
    store.w("INSERT INTO runs (run_id, path, status, conclusion) VALUES (?,?,?,?)",
            (100, YML_A, "completed", "success"))
    store.w("INSERT INTO run_jobs (job_id, run_id, name, log_path) VALUES (?,?,?,?)",
            (500, 100, "job", "reports/gha_tracker/logs/100/500.log.gz"))
    store.w("INSERT INTO findings (run_id, job_id, workflow, run_conclusion,"
            " category, severity, sample) VALUES (?,?,?,?,?,?,?)",
            (100, 500, YML_A, "success", "module_not_found", "high", "evidence gone"))

    T.remine(store, tmp_path / "no_such_logs")

    # Unreadable is not clean: the row survives rather than being deleted.
    assert store.q("SELECT sample FROM findings WHERE job_id=500") == [("evidence gone",)]


def test_cli_remine_yaml_changed_uses_no_api(tmp_path, monkeypatch):
    d = _workflow_dir(tmp_path)
    monkeypatch.setattr(T, "WORKFLOW_DIR", d)
    monkeypatch.setattr(T, "SUMMARY", tmp_path / "SUMMARY.md")
    store = T.Store(tmp_path / "t.sqlite3")
    T.refresh_workflow_rows(store)
    sha_a = T._workflow_sha(store, YML_A)
    _seed_job(store, tmp_path, 500, 100, YML_A, sha_a)
    old_sha = sha_a
    (d / "alpha.yml").write_text("name: alpha\njobs:\n  a:\n    steps: []\n# edit\n")

    def _explode(*_a, **_k):
        raise AssertionError("--remine-yaml-changed must not touch the network")

    monkeypatch.setattr(T, "Api", _explode)
    monkeypatch.setattr(sys, "argv", ["gha_job_tracker.py",
                                     "--db", str(tmp_path / "t.sqlite3"),
                                     "--remine-yaml-changed"])
    assert T.main() == 0
    assert T._workflow_sha(store, YML_A) != old_sha
    assert _stale_paths(store) == []
    meta = dict(store.q("SELECT key, value FROM meta"))
    assert meta["yaml_changed_paths"] == '["%s"]' % YML_A
    assert meta["yaml_changed_remine"] == '{"jobs": 1, "findings": 1}'


# ------------------------------------------------- workflow state / registry
# A file-only inventory cannot answer "is every scheduled job covered?": a
# workflow disabled on GitHub still declares its cron on disk, and a workflow
# that lives only on the default branch has no file here at all. Both were
# invisible or actively misleading before these tests.

def test_refresh_preserves_the_api_state(tmp_path, monkeypatch):
    d = _workflow_dir(tmp_path)
    monkeypatch.setattr(T, "WORKFLOW_DIR", d)
    store = T.Store(tmp_path / "t.sqlite3")
    T.refresh_workflow_rows(store)
    store.w("UPDATE workflows SET state=?, wf_id=? WHERE path=?",
            ("disabled_manually", 42, YML_A))
    T.refresh_workflow_rows(store)          # INSERT OR REPLACE used to wipe both
    assert store.q("SELECT state, wf_id FROM workflows WHERE path=?", (YML_A,))[0] \
        == ("disabled_manually", 42)


def test_registry_only_workflow_is_recorded_without_inventing_a_schedule(
        tmp_path, monkeypatch):
    d = _workflow_dir(tmp_path)
    monkeypatch.setattr(T, "WORKFLOW_DIR", d)
    store = T.Store(tmp_path / "t.sqlite3")
    T.refresh_workflow_rows(store)
    only = ".github/workflows/ghost.yml"
    added = T.upsert_registry_workflows(store, {
        YML_A: {"id": 1, "state": "active", "name": "alpha"},
        only: {"id": 7, "state": "disabled_manually", "name": "ghost"},
    })
    assert added == [only]
    state, crons, sha = store.q(
        "SELECT state, crons, yaml_sha FROM workflows WHERE path=?", (only,))[0]
    assert (state, crons, sha) == ("disabled_manually", None, None)
    # The file-backed row keeps its disk-derived crons and gains the API state.
    assert store.q("SELECT state, yaml_sha IS NOT NULL FROM workflows WHERE path=?",
                   (YML_A,))[0] == ("active", 1)


def test_disabled_scheduled_workflow_is_reported(tmp_path, monkeypatch):
    d = _workflow_dir(tmp_path)
    (d / "alpha.yml").write_text(
        "name: alpha\non:\n  schedule:\n    - cron: '5 * * * *'\njobs:\n  a:\n    steps: []\n")
    monkeypatch.setattr(T, "WORKFLOW_DIR", d)
    store = T.Store(tmp_path / "t.sqlite3")
    T.refresh_workflow_rows(store)
    store.w("UPDATE workflows SET state='disabled_manually' WHERE path=?", (YML_A,))
    store.w("INSERT OR REPLACE INTO runs (run_id, path, status, conclusion, created_at)"
            " VALUES (?,?,?,?,?)", (1, YML_A, "completed", "success", "2026-06-04T12:33:00Z"))
    out = tmp_path / "SUMMARY.md"
    T.write_report(store, out)
    text = out.read_text()
    assert "Scheduled workflows that are disabled on GitHub" in text
    assert f"| `{YML_A}` | `5 * * * *` | 2026-06-04T12:33:00Z |" in text
