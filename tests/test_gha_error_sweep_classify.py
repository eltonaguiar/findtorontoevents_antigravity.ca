"""Regression tests for tools/gha_error_sweep.py::classify.

Why these exist
    The first version of the classifier matched signatures against the WHOLE job
    log, so `python -m pip install ... pytest-timeout` on the install line made
    every ci-tests failure look like a timeout — 11 assertion failures were
    reported as timeouts, and a whole triage was built on it. The second version
    (annotations + last 60 lines) went the other way and could not see the
    ordinary Python log lines where most of this repo's failures print.

    These tests pin both directions: a command echo must never produce a
    signature, and a real failure in mid-log must still classify.
"""

import importlib.util
import pathlib
import sys

import pytest

TOOL = pathlib.Path(__file__).resolve().parents[1] / "tools" / "gha_error_sweep.py"


@pytest.fixture(scope="module")
def sweep():
    spec = importlib.util.spec_from_file_location("gha_error_sweep", TOOL)
    module = importlib.util.module_from_spec(spec)
    sys.modules["gha_error_sweep"] = module
    spec.loader.exec_module(module)
    return module


def test_install_line_does_not_become_a_timeout(sweep):
    """The exact false positive that corrupted the 2026-12-02 census."""
    log = (
        "2026-12-02T03:12:44Z ##[group]Run python -m pip install pytest-timeout\n"
        '2026-12-02T03:12:44Z python -m pip install "pytest>=7,<9" pytest-cov pytest-timeout\n'
        "2026-12-02T03:13:00Z Successfully installed pytest-8.3.4 pytest-timeout-2.3.1\n"
        "2026-12-02T03:20:00Z   assert 373 == 374\n"
        "2026-12-02T03:20:02Z ##[error]Process completed with exit code 1.\n"
    )
    signature, _ = sweep.classify(log)
    assert signature != "timeout"
    assert signature == "assert_failure"


def test_timeout_flag_in_the_pytest_command_is_ignored(sweep):
    log = (
        "2026Z Run pytest tests/ --timeout=120 --timeout-method=thread\n"
        "2026Z 2 failed, 8451 passed\n"
        "2026Z ##[error]Process completed with exit code 1.\n"
    )
    assert sweep.classify(log)[0] != "timeout"


def test_real_timeout_still_matches(sweep):
    log = (
        "2026Z ERROR: step timed out after 1800 seconds\n"
        "2026Z ##[error]The job running on runner has exceeded the maximum\n"
    )
    assert sweep.classify(log)[0] == "timeout"


def test_mid_log_failure_is_still_found(sweep):
    """v2 (annotations + last 60 lines only) missed this shape entirely."""
    filler = "\n".join(f"2026Z INFO line {i}" for i in range(200))
    log = (
        "2026Z INFO start\n"
        f"{filler}\n"
        "2026Z ERROR DB freshness RED -- genuine staleness in: backtests\n"
        f"{filler}\n"
    )
    assert sweep.classify(log)[0] == "db_freshness_gate"


def test_push_race_and_sign_coherence(sweep):
    race = "2026Z  ! [remote rejected] main -> main (cannot lock ref)\n2026Z error: failed to push some refs\n"
    assert sweep.classify(race)[0] == "push_race"
    sign = "2026Z ##[error]Sign-flip count regressed: 1 > 0 baseline.\n"
    assert sweep.classify(sign)[0] == "sign_coherence"


def test_benign_line_filter_keeps_outcomes(sweep):
    """The deny-list must remove command echoes, not error text."""
    kept = sweep.usable_lines(
        "2026Z python -m pip install pytest-timeout\n"
        "2026Z TimeoutError: operation exceeded budget\n"
    )
    assert len(kept) == 1
    assert "TimeoutError" in kept[0]


def test_empty_log_classifies_to_none_not_a_guess(sweep):
    assert sweep.classify("") == (None, None)
    assert sweep.classify("2026Z Process completed with exit code 1.\n") == (None, None)


# ─────────────────────────────────────────────────────────────────────────────
# Regression tests for tools/gha_stagger_minute_zero.py::CRON_RE
#
# Same failure shape as the classifier above: a regex applied to the wrong
# scope. The writer's cron pattern allowed a dash anywhere on the line and any
# non-space minute, so it matched this PROSE COMMENT on origin/main:
#
#     -cron: a PR that touches the validation or
#
# and then died on int('a'), aborting a 400-file sweep (2026-12-02). It also
# wrote before validating, so the crash left invalid YAML on disk in the
# throwaway worktree it was tested in.
# ─────────────────────────────────────────────────────────────────────────────

STAGGER = TOOL.parent / "gha_stagger_minute_zero.py"


@pytest.fixture(scope="module")
def stagger():
    spec = importlib.util.spec_from_file_location("gha_stagger_minute_zero", STAGGER)
    module = importlib.util.module_from_spec(spec)
    sys.modules["gha_stagger_minute_zero"] = module
    spec.loader.exec_module(module)
    return module


def test_prose_comment_is_not_a_cron(stagger):
    """The exact line that crashed the sweep."""
    assert [m.group("minute") for m in stagger.CRON_RE.finditer(
        "  #-cron: a PR that touches the validation or")] == []


@pytest.mark.parametrize("line,expected", [
    ("    - cron: '0 * * * *'", "0"),
    ("    - cron: 0 5 * * *", "0"),
    ("    - cron: '*/10 * * * *'", "*/10"),
    ('      - cron: "0 3 * * 0"', "0"),
    ("    - cron: '30,0 * * * *'", "30,0"),
])
def test_real_crons_still_match(stagger, line, expected):
    hits = [m.group("minute") for m in stagger.CRON_RE.finditer(line)]
    assert hits == [expected]


def test_unparseable_minute_never_raises(stagger):
    """One bad line must not abort a 400-file sweep."""
    assert stagger.expand_minutes("a") == set()
    assert stagger.needs_move("a") is False


def test_step_cron_expands_to_its_real_minutes(stagger):
    assert len(stagger.expand_minutes("*/10")) == 6
