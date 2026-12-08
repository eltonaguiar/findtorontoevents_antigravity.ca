"""Tests for tools/collect_test_inventory.py.

The tool exists because the workflow gate executes ten files and no workflow
executes the other ~790. `pytest --collect-only` is the cheap measurement of
the whole tree -- but a single invocation is not honest: a test module (or a
module it imports) that calls ``sys.exit()`` on import aborts the ENTIRE pytest
session with ``INTERNALERROR ... SystemExit`` and pytest then reports only the
handful of tests collected before it. Observed on this repo locally: 59 tests
for a tree that holds >8,000.

These tests pin the parsing and the retry loop that makes the number honest,
including one end-to-end case that builds a tree with a real session-aborting
module and asserts the count survives it.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tools.collect_test_inventory import (  # noqa: E402
    error_lines,
    find_aborting_file,
    parse_pytest_counts,
)

TOOL = REPO_ROOT / "tools" / "collect_test_inventory.py"


# --------------------------------------------------------------------------- #
# parse_pytest_counts
# --------------------------------------------------------------------------- #
def test_collect_only_summary_is_parsed():
    c = parse_pytest_counts("some::test\n\n8148 tests collected, 116 errors in 24.72s\n")
    assert c["collected"] == 8148
    assert c["errors"] == 116
    assert c["duration_s"] == 24.72
    assert c["raw_summary"] == "8148 tests collected, 116 errors in 24.72s"


def test_singular_error_is_parsed():
    c = parse_pytest_counts("59 tests collected, 1 error in 1.05s")
    assert (c["collected"], c["errors"]) == (59, 1)


def test_clean_collection_reports_zero_errors():
    c = parse_pytest_counts("3236 tests collected in 3.45s")
    assert c["collected"] == 3236
    assert c["errors"] == 0


def test_empty_tree_is_zero_not_unknown():
    c = parse_pytest_counts("no tests collected in 0.10s")
    assert c["collected"] == 0
    assert c["errors"] == 0


def test_run_summary_is_parsed_for_the_guard_counts():
    c = parse_pytest_counts("....\n2 failed, 133 passed in 31.51s\n")
    assert (c["failed"], c["passed"]) == (2, 133)


def test_warnings_are_not_counted_as_errors():
    c = parse_pytest_counts("135 passed, 3 warnings in 4.52s")
    assert (c["passed"], c["warnings"], c["errors"]) == (135, 3, 0)


def test_deselected_and_skipped_are_reported_separately():
    c = parse_pytest_counts("135 passed, 4 skipped, 2 deselected in 4.52s")
    assert (c["passed"], c["skipped"], c["deselected"]) == (135, 4, 2)


# --------------------------------------------------------------------------- #
# error_lines / find_aborting_file
# --------------------------------------------------------------------------- #
def test_error_lines_are_extracted_verbatim():
    text = "ERROR tests/a.py - ImportError: no module\nERROR tests/b.py\n1 error in 1s"
    assert error_lines(text) == ["ERROR tests/a.py - ImportError: no module", "ERROR tests/b.py"]


def test_aborting_file_found_in_absolute_traceback():
    text = (
        "INTERNALERROR> Traceback (most recent call last):\n"
        'INTERNALERROR>   File "C:\\repo\\tests\\test_boom.py", line 3, in <module>\n'
        "INTERNALERROR> SystemExit: 2\n"
    )
    assert find_aborting_file(text).replace("\\", "/").endswith("tests/test_boom.py")


def test_aborting_file_found_in_relative_traceback():
    text = (
        "INTERNALERROR> Traceback\n"
        'INTERNALERROR>   File "tests/test_boom.py", line 3, in <module>\n'
        "INTERNALERROR> SystemExit: 2\n"
    )
    assert find_aborting_file(text).replace("\\", "/").endswith("tests/test_boom.py")


def test_no_internal_error_means_no_aborting_file():
    assert find_aborting_file("ERROR tests/a.py - ImportError\n1 error in 1s\n") is None


def test_internal_error_without_a_tests_frame_returns_none():
    text = 'INTERNALERROR>   File "C:\\repo\\alpha_engine\\thing.py", line 1\nINTERNALERROR> SystemExit\n'
    assert find_aborting_file(text) is None


# --------------------------------------------------------------------------- #
# end-to-end: the retry loop survives a session-aborting module
# --------------------------------------------------------------------------- #
def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def test_count_survives_a_module_that_exits_during_collection(tmp_path):
    tests_dir = tmp_path / "tests"
    _write(tests_dir / "test_normal.py",
           "def test_one():\n    assert True\n\n\ndef test_two():\n    assert True\n")
    _write(tests_dir / "test_boom.py",
           "import sys\n\nsys.exit(2)  # the repo's LOUD env-delta guard shape\n\n\n"
           "def test_never_reached():\n    assert True\n")

    out_json = tmp_path / "collect.json"

    def measure():
        proc = subprocess.run(
            [sys.executable, str(TOOL), "--collect-only", str(tests_dir),
             "--json", str(out_json), "--budget-seconds", "120"],
            capture_output=True, text=True, cwd=str(REPO_ROOT), timeout=240,
        )
        return proc, json.loads(out_json.read_text(encoding="utf-8"))

    proc, rec = measure()
    if not rec["aborted_files"] or rec["collected"] != 2:
        # A module written seconds ago can fail to import on Windows (a scanner
        # holding the file), which pytest reports as an ordinary collection
        # error and masks the abort this test is about. That is a fixture
        # artifact, not the tool's; measure once more before claiming a defect.
        proc, rec = measure()
    assert proc.returncode == 0, proc.stdout + proc.stderr

    # The tree holds two collectable tests; the aborting module must not hide them.
    assert rec["collected"] == 2, rec
    assert rec["status"] == "COMPLETE"
    assert [Path(a["file"]).name for a in rec["aborted_files"]] == ["test_boom.py"]
    # And the abort is reported in the log, not swallowed.
    assert "test_boom.py" in proc.stdout
    assert "STATUS: COMPLETE" in proc.stdout


def test_tool_refuses_to_run_without_the_collect_only_flag():
    """The mode flag is not decoration: it is the promise that nothing executes."""
    proc = subprocess.run(
        [sys.executable, str(TOOL), "tests/"],
        capture_output=True, text=True, cwd=str(REPO_ROOT), timeout=120,
    )
    assert proc.returncode == 4
    assert "--collect-only" in proc.stderr
    assert "never executes" in proc.stderr
