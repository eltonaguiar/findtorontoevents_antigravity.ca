"""Tests for tools/time_full_suite.py — the full-suite timing measurement.

The parser is the load-bearing part: a wrong summary line or a mis-bucketed
failure would publish a number the decision doc then quotes. Everything here is
pure-text except `measure`, which is exercised against a stub process so the
timeout path is real without running pytest.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "tools"))

import time_full_suite as tfs  # noqa: E402


# A verbatim summary line from CI (run 47999029227, job 147249488524, Python 3.12).
REAL_LINE = "= 1 failed, 9586 passed, 67 skipped, 87 deselected, 2 xfailed, 4 warnings in 250.59s (0:04:10) ="


# --- summary line ----------------------------------------------------------- #
def test_reports_counts_and_seconds_from_a_real_ci_line():
    line, counts, seconds = tfs.parse_summary_line(f"noise\n{REAL_LINE}\n")
    assert line == "1 failed, 9586 passed, 67 skipped, 87 deselected, 2 xfailed, 4 warnings in 250.59s (0:04:10)"
    assert counts == {"failed": 1, "passed": 9586, "skipped": 67, "deselected": 87,
                      "xfailed": 2, "warning": 4}
    assert seconds == pytest.approx(250.59)


def test_last_summary_wins_because_a_crash_can_print_an_earlier_one():
    text = "1 passed in 0.10s\n=== 2 failed, 1 passed in 9.00s ==="
    line, counts, seconds = tfs.parse_summary_line(text)
    assert "2 failed" in line
    assert counts == {"failed": 2, "passed": 1}
    assert seconds == pytest.approx(9.0)


def test_no_tests_ran_is_a_measurement_not_an_absence():
    line, counts, seconds = tfs.parse_summary_line("=== no tests ran in 0.01s ===")
    assert line == "no tests ran in 0.01s"
    assert counts == {}
    assert seconds == pytest.approx(0.01)


def test_error_singular_and_plural_normalise_to_one_key():
    _, counts, _ = tfs.parse_summary_line("=== 2 errors, 1 error in 3.0s ===")
    assert counts == {"error": 3}


def test_empty_output_has_no_summary():
    assert tfs.parse_summary_line("") == (None, {}, None)


def test_a_line_with_counts_but_no_duration_is_not_a_summary():
    assert tfs.parse_summary_line("INFO 12 passed")[0] is None


# --- failure parsing -------------------------------------------------------- #
def test_parses_failed_and_error_entries_with_the_first_dash_only():
    text = (
        "FAILED tests/test_a.py::test_one - AssertionError: assert 1 == 2 - wrong ordering\n"
        "ERROR tests/test_b.py - ModuleNotFoundError: No module named 'yfinance'\n"
        "FAILED tests/test_c.py::TestX::test_y - KeyError: 'NAV'\n"
    )
    got = tfs.parse_failures(text)
    assert [f["kind"] for f in got] == ["FAILED", "ERROR", "FAILED"]
    assert got[0]["nodeid"] == "tests/test_a.py::test_one"
    assert got[0]["cls"] == "AssertionError"
    assert got[0]["detail"].startswith("AssertionError: assert 1 == 2 - wrong ordering")
    assert got[1]["nodeid"] == "tests/test_b.py"
    assert got[1]["cls"] == "ModuleNotFoundError"
    assert got[2]["cls"] == "KeyError"


def test_ignores_prose_lines_that_mention_failed():
    text = "the FAILED tests are listed below\nFAILED tests/test_a.py::test_one - AssertionError: x\n"
    assert len(tfs.parse_failures(text)) == 1


COLLECTION_ABORT = """==================================== ERRORS ====================================
_____________________ ERROR collecting tests/test_bad.py ______________________
ImportError while importing test module 'x'.
Traceback:
tests/test_bad.py:1: in <module>
    import nonexistent_module_xyz
E   ModuleNotFoundError: No module named 'nonexistent_module_xyz'
=========================== short test summary info ===========================
ERROR tests/test_bad.py
!!!!!!!!!!!!!!!!!!! Interrupted: 1 error during collection !!!!!!!!!!!!!!!!!!!!
1 error in 0.14s
"""


def test_collection_error_gets_its_class_from_the_traceback_block():
    (entry,) = tfs.parse_failures(COLLECTION_ABORT)
    assert entry["nodeid"] == "tests/test_bad.py"
    assert entry["detail"].startswith("ModuleNotFoundError: No module named")
    assert entry["cls"] == "ModuleNotFoundError"
    assert tfs.bucket_for(entry) == "environment"


def test_interrupted_collection_is_recorded():
    assert tfs.parse_interrupted(COLLECTION_ABORT) == 1
    assert tfs.parse_interrupted("=== 3 passed in 1.0s ===") is None


def test_interrupted_collection_is_not_published_as_a_suite_runtime():
    result = tfs.build_result(_run(COLLECTION_ABORT, exit_code=2), "tests/", 1440)
    assert result["status_rc"] == 3, "a collection abort must not read as a measured runtime"
    assert result["interrupted_at_collection"] == 1
    assert result["failures"]["buckets"]["environment"] == 1
    md = tfs.render_summary(result)
    assert "collection aborted" in md
    assert "NOT the suite's runtime" in md


def test_assert_line_without_a_class_is_an_assertion():
    assert tfs.exception_class("assert 3 == 4") == "AssertionError"


# --- classification --------------------------------------------------------- #
def test_missing_module_is_environment():
    e = {"kind": "ERROR", "nodeid": "tests/x.py", "cls": "ModuleNotFoundError",
         "detail": "ModuleNotFoundError: No module named 'yfinance'"}
    assert tfs.bucket_for(e) == "environment"


def test_unreachable_mysql_is_environment_even_through_a_generic_class():
    e = {"kind": "FAILED", "nodeid": "tests/x.py::t", "cls": "Unknown",
         "detail": "Can't connect to MySQL server on 'db' (111)"}
    assert tfs.bucket_for(e) == "environment"


def test_assertion_error_is_assertion():
    e = {"kind": "FAILED", "nodeid": "tests/x.py::t", "cls": "AssertionError",
         "detail": "AssertionError: Workflow action pins below the fleet floor:"}
    assert tfs.bucket_for(e) == "assertion"


def test_logic_exception_is_other_not_environment():
    e = {"kind": "FAILED", "nodeid": "tests/x.py::t", "cls": "KeyError", "detail": "KeyError: 'NAV'"}
    assert tfs.bucket_for(e) == "other"


def test_classify_counts_buckets_and_classes():
    entries = tfs.parse_failures(
        "FAILED tests/a.py::t1 - ModuleNotFoundError: No module named 'x'\n"
        "FAILED tests/b.py::t2 - AssertionError: nope\n"
        "FAILED tests/c.py::t3 - AssertionError: also nope\n"
        "FAILED tests/d.py::t4 - TypeError: bad\n"
    )
    got = tfs.classify(entries)
    assert got["total"] == 4
    assert got["buckets"] == {"environment": 1, "assertion": 2, "other": 1}
    assert got["classes"]["AssertionError"]["count"] == 2
    assert got["classes"]["AssertionError"]["bucket"] == "assertion"
    assert got["classes"]["AssertionError"]["example"].startswith("FAILED tests/b.py::t2")


def test_dedupe_examples_keeps_the_first_per_class():
    entries = tfs.parse_failures(
        "FAILED a.py::t1 - AssertionError: one\n"
        "FAILED b.py::t2 - AssertionError: two\n"
        "FAILED c.py::t3 - KeyError: three\n"
    )
    got = tfs.dedupe_examples(entries, limit=10)
    assert [f["nodeid"] for f in got] == ["a.py::t1", "c.py::t3"]


def test_dedupe_examples_honours_the_limit():
    classes = ["ValueError", "TypeError", "KeyError", "IndexError", "RuntimeError",
               "AttributeError", "AssertionError"]
    text = "".join(f"FAILED t{i}.py::t - {cls}: boom\n" for i, cls in enumerate(classes))
    # Seven distinct classes, so only the limit can cap the list.
    parsed = tfs.parse_failures(text)
    assert len(parsed) == 7
    assert len(tfs.dedupe_examples(parsed, limit=3)) == 3


# --- result assembly -------------------------------------------------------- #
def _run(output: str, exit_code: int = 0, timed_out: bool = False, duration: float = 12.5) -> dict:
    return {"command": ["python", "-m", "pytest", "tests/"], "exit_code": exit_code,
            "timed_out": timed_out, "duration_s": duration, "output": output, "log_path": "x.log"}


def test_clean_run_is_status_zero():
    result = tfs.build_result(_run("=== 9377 passed in 120.00s ==="), "tests/", 1440)
    assert result["status_rc"] == 0
    assert result["counts"]["passed"] == 9377
    assert result["timed_out"] is False


def test_failing_run_is_status_one_and_names_the_buckets():
    result = tfs.build_result(
        _run("FAILED t.py::t - AssertionError: x\n" + REAL_LINE, exit_code=1), "tests/", 1440)
    assert result["status_rc"] == 1
    assert result["failures"]["buckets"]["assertion"] == 1
    assert result["pytest_reported_seconds"] == pytest.approx(250.59)


def test_timeout_is_status_two_and_keeps_the_duration():
    result = tfs.build_result(_run("partial output, no summary", exit_code=-9, timed_out=True,
                                   duration=1440.3), "tests/", 1440)
    assert result["status_rc"] == 2
    assert result["duration_s"] == pytest.approx(1440.3)
    assert "1440" in result["duration_human"]


def test_output_without_summary_or_failures_is_status_three():
    assert tfs.build_result(_run("KeyboardInterrupt", exit_code=2), "tests/", 1440)["status_rc"] == 3


def test_pytest_exit_5_with_no_summary_is_not_a_pass():
    """Exit 5 is 'no tests collected'; a green summary is required for status 0."""
    assert tfs.build_result(_run("", exit_code=5), "tests/", 1440)["status_rc"] in (1, 3)


# --- rendering -------------------------------------------------------------- #
def test_summary_renders_duration_summary_and_buckets():
    result = tfs.build_result(
        _run("FAILED t.py::t - ModuleNotFoundError: No module named 'x'\n" + REAL_LINE,
             exit_code=1, duration=251.2),
        "tests/", 1440)
    md = tfs.render_summary(result)
    assert "wall clock" in md
    assert "**4 m 11 s" in md
    assert "9586 passed" in md
    assert "| environment | 1 |" in md
    # The caveat that keeps local collection numbers from being quoted as CI's.
    assert "8,148 collected + 116 collection errors" in md
    assert "--tb=line" in md


def test_summary_says_none_produced_when_there_is_no_summary_line():
    md = tfs.render_summary(tfs.build_result(_run("", exit_code=-9, timed_out=True), "tests/", 1440))
    assert "none produced" in md
    assert "**yes**" in md


def test_json_round_trips_without_the_raw_output(tmp_path):
    result = tfs.build_result(_run("=== 1 passed in 0.10s ==="), "tests/", 1440)
    tmp = tmp_path / "timing.json"
    tfs.write_json(str(tmp), result)
    payload = json.loads(tmp.read_text(encoding="utf-8"))
    assert payload["counts"]["passed"] == 1
    assert "output" not in payload
    assert payload["schema_version"] == 1


def test_markdown_copy_is_written_for_a_later_step(tmp_path):
    """A later step cannot read the previous step's $GITHUB_STEP_SUMMARY.

    Driven through `main()` with a target that cannot be collected: this asserts
    the FILES the workflow reads, not a suite result, so it stays honest and fast
    without nesting one pytest session inside another.
    """
    md_path = tmp_path / "summary.md"
    summary_path = tmp_path / "step_summary.md"
    rc = tfs.main([
        "--target", str(tmp_path / "no_such_suite"),
        "--json", str(tmp_path / "t.json"),
        "--log-file", str(tmp_path / "t.log"),
        "--markdown-file", str(md_path),
        "--summary-file", str(summary_path),
    ])
    markdown = md_path.read_text(encoding="utf-8")
    assert markdown.startswith("## Full-suite timing")
    assert summary_path.read_text(encoding="utf-8") == markdown
    assert json.loads((tmp_path / "t.json").read_text(encoding="utf-8"))["status_rc"] in (1, 3)
    assert rc in (1, 3)


def test_human_duration_formats_seconds_minutes_and_hours():
    assert tfs.human_duration(9.4) == "9.4 s"
    assert tfs.human_duration(251.2) == "4 m 11 s (251.2 s)"
    assert tfs.human_duration(3700) == "1 h 01 m (3700.0 s)"


# --- the command and the timeout path -------------------------------------- #
def test_command_is_the_plain_suite_plus_traceback_formatting():
    cmd = tfs.build_command("tests/")
    assert cmd[1:4] == ["-m", "pytest", "tests/"]
    assert cmd[4:] == ["-q", "-p", "no:cacheprovider", "--tb=line"]
    assert tfs.build_command("tests/", ["-x"])[-1] == "-x"


def test_measure_kills_a_process_at_the_budget(tmp_path):
    cmd = [sys.executable, "-c", "import time; print('=== 1 passed in 0.01s ==='); time.sleep(30)"]
    run = tfs.measure(cmd, budget_seconds=1.0, log_path=str(tmp_path / "out.log"))
    assert run["timed_out"] is True
    assert 0.9 <= run["duration_s"] < 25
    assert "1 passed in 0.01s" in run["output"]


def test_measure_records_a_clean_exit(tmp_path):
    cmd = [sys.executable, "-c", "print('=== 3 passed in 0.02s ===')"]
    run = tfs.measure(cmd, budget_seconds=60, log_path=str(tmp_path / "out.log"))
    assert run["timed_out"] is False
    assert run["exit_code"] == 0
    assert tfs.build_result(run, "tests/", 60)["counts"]["passed"] == 3


def test_the_hard_stop_stays_under_the_workflow_timeout():
    """`timeout 1500` in the workflow wraps a 1440 s inner budget on purpose."""
    workflow = (REPO_ROOT / ".github" / "workflows" / "full-suite-timing.yml").read_text(encoding="utf-8")
    assert "timeout 1500" in workflow
    assert "--budget-seconds" in workflow
