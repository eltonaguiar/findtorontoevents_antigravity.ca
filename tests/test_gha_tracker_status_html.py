#!/usr/bin/env python3
"""Tests for tools/gha_tracker_status_html.py (stdlib only, no network)."""

from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tools.gha_tracker_status_html import parse_missing_path, render  # noqa: E402


def _db(tmp_path: Path) -> Path:
    db = tmp_path / "tracker.sqlite3"
    cx = sqlite3.connect(db)
    cx.executescript(
        """
        CREATE TABLE workflows (path TEXT PRIMARY KEY, name TEXT, wf_id INTEGER);
        CREATE TABLE runs (run_id INTEGER PRIMARY KEY, path TEXT, event TEXT,
            status TEXT, conclusion TEXT, created_at TEXT, head_sha TEXT,
            attempt INTEGER, duration_s INTEGER);
        CREATE TABLE run_jobs (job_id INTEGER PRIMARY KEY, run_id INTEGER,
            name TEXT, status TEXT, conclusion TEXT, steps_failed INTEGER,
            masked_step_failures INTEGER, log_path TEXT, log_bytes INTEGER,
            log_truncated INTEGER, steps INTEGER, findings INTEGER, attempt INTEGER);
        CREATE TABLE findings (id INTEGER PRIMARY KEY AUTOINCREMENT, run_id INTEGER,
            job_id INTEGER, workflow TEXT, run_conclusion TEXT, category TEXT,
            severity TEXT, sample TEXT);
        CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT);
        """
    )
    cx.execute("INSERT INTO workflows VALUES ('.github/workflows/a.yml','A',1)")
    cx.execute("INSERT INTO workflows VALUES ('.github/workflows/b.yml','B',2)")
    cx.executemany(
        "INSERT INTO runs VALUES (?,?,?,?,?,?,?,?,?)",
        [
            (1, ".github/workflows/a.yml", "push", "completed", "success",
             "2026-12-08T10:00:00Z", "sha1", 1, 60),
            (2, ".github/workflows/a.yml", "push", "completed", "failure",
             "2026-12-08T11:00:00Z", "sha0", 1, 60),
            (3, ".github/workflows/b.yml", "schedule", "completed", "success",
             "2026-12-08T10:30:00Z", "sha2", 1, 60),
        ],
    )
    cx.executemany(
        "INSERT INTO run_jobs VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
        [
            (10, 1, "job", "completed", "success", 0, 0, "logs/1/10.log.gz", 5, 0, 1, 0, 1),
            (11, 2, "job", "completed", "failure", 1, 0, None, 0, 0, 1, 0, 1),
            (12, 3, "job", "completed", "success", 0, 0, "logs/3/12.log.gz", 5, 0, 1, 0, 1),
        ],
    )
    cx.executemany(
        "INSERT INTO findings (run_id, job_id, workflow, run_conclusion, category,"
        " severity, sample) VALUES (?,?,?,?,?,?,?)",
        [
            (1, 10, ".github/workflows/a.yml", "success", "missing_file", "medium",
             "2026-12-08T10:00:00Z   [WARN] Could not load /home/runner/work/r/r/mercury2/data/active_picks.json: [Errno 2] No such file or directory"),
            (1, 10, ".github/workflows/a.yml", "success", "module_not_found", "high",
             "ModuleNotFoundError: No module named 'alpha_engine'"),
            (3, 12, ".github/workflows/b.yml", "success", "rate_limited", "medium",
             "[warn] rate limit reached"),
        ],
    )
    cx.commit()
    cx.close()
    return db


def test_parse_missing_path_loader_warning():
    line = ("  [WARN] Could not load /x/mercury2/data/active_picks.json: "
            "[Errno 2] No such file or directory")
    assert parse_missing_path(line) == "/x/mercury2/data/active_picks.json"


def test_parse_missing_path_file_not_found_error():
    line = ("FileNotFoundError: [Errno 2] No such file or directory: "
            "'/x/battleground/data/active_picks.json'")
    assert parse_missing_path(line) == "/x/battleground/data/active_picks.json"


def test_parse_missing_path_ignores_unparseable_lines():
    assert parse_missing_path("some other No such file or directory text") is None


def test_render_reports_counts_latest_runs_and_absent_inputs(tmp_path):
    html = render(_db(tmp_path))
    # totals
    assert ">2</span><span class=\"l\">workflows" in html
    assert ">3</span><span class=\"l\">runs" in html
    assert ">2</span><span class=\"l\">jobs with log text" in html
    # latest run per workflow: a.yml's newest is run 2 (failure), b.yml is green -> 1 of 2
    assert ">1/2</span><span class=\"l\">latest runs green" in html
    assert "class='failure'>failure" in html.replace('"', "'")
    # category rows, with the upstream caveat only on rate_limited
    assert "module_not_found" in html
    assert "upstream / not a repo defect" in html
    # absent input is keyed by path, not by the whole log line
    assert "/home/runner/work/r/r/mercury2/data/active_picks.json" in html
    assert "Could not load" not in html.split("Inputs absent at scan time")[1]
