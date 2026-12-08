"""Contract tests for .github/workflows/full-suite-timing.yml.

The job is a measurement, and the properties that keep it one are structural, so
they are pinned here rather than trusted to review:

  * it is not a gate -- `continue-on-error: true`, a `::warning` on every non-zero
    measurement code, and no `push`/`pull_request` trigger at all;
  * it cannot interfere with the guards -- its own `concurrency.group`, a cron
    that cannot fire at minute 0, and a hard stop under the job timeout;
  * it measures the suite the same way CI collects it -- `requirements.txt`
    installed first, `timeout 1500` around a smaller inner budget;
  * `verification-tests.yml` keeps running its pinned guards and its collect-only
    measurement: the timing job sits BESIDE the green path, never inside it.
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
WORKFLOW = REPO_ROOT / ".github" / "workflows" / "full-suite-timing.yml"
GUARDS = REPO_ROOT / ".github" / "workflows" / "verification-tests.yml"

# Fleet floor enforced by tests/test_action_pin_baseline.py (MIN_MAJOR).
FLOOR = {"actions/checkout": 6, "actions/setup-python": 6, "actions/upload-artifact": 6}


@pytest.fixture(scope="module")
def workflow() -> dict:
    return yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def on_block(workflow) -> dict:
    # PyYAML 6 parses a bare `on` key as the boolean True.
    return workflow.get("on", workflow.get(True))


@pytest.fixture(scope="module")
def job(workflow) -> dict:
    assert list(workflow["jobs"]) == ["full-suite-timing"]
    return workflow["jobs"]["full-suite-timing"]


def _steps(job) -> list[dict]:
    return job["steps"]


def _step(job, needle: str) -> dict:
    for s in _steps(job):
        blob = (s.get("name", "") + "\n" + str(s.get("run", "")) + "\n" + str(s.get("uses", "")))
        if needle in blob:
            return s
    raise AssertionError(f"no step mentions {needle!r}")


# --- it is a measurement, not a gate --------------------------------------- #
def test_name_says_it_is_a_timing_job(workflow):
    assert workflow["name"] == "Full Suite Timing (non-blocking)"


def test_only_dispatch_and_a_nightly_schedule_can_trigger_it(on_block):
    assert set(on_block) == {"workflow_dispatch", "schedule"}, (
        "a push/pull_request trigger would add a full suite to every commit"
    )
    crons = [entry["cron"] for entry in on_block["schedule"]]
    assert len(crons) == 1
    fields = crons[0].split()
    # Decision 2026-12-08 ("nightly only"): the unfiltered tree -- every marker and
    # every known-drift-quarantined test, none of which the per-push gate executes --
    # must be measured every day, not once a week. Pin the recurrence, not just the
    # trigger set, so a silent regression to weekly fails a test.
    assert fields[2:] == ["*", "*", "*"], f"schedule must recur daily, got {crons[0]!r}"
    minute_field = fields[0]
    # workflow-lint.yml runs tools/gha_stagger_minute_zero.py --verify, which
    # fails the build on any cron that can fire at minute 0.
    assert minute_field != "0" and not re.fullmatch(r"\*/(\d{1,2})", minute_field)
    assert 0 not in _expand(minute_field)


def _expand(field: str) -> set[int]:
    out: set[int] = set()
    for part in field.split(","):
        if "-" in part:
            a, b = part.split("-", 1)
            out.update(range(int(a), int(b) + 1))
        else:
            out.add(int(part))
    return out


def test_dispatch_takes_a_budget_under_the_hard_stop(on_block):
    budget = on_block["workflow_dispatch"]["inputs"]["budget_seconds"]["default"]
    assert int(budget) < 1500, "the inner budget must fire before `timeout 1500`"


def test_the_job_cannot_redden_anything(job):
    assert job["continue-on-error"] is True
    timing = _step(job, "tools/time_full_suite.py")
    assert timing.get("continue-on-error") is True
    # The masking linter (scripts/lint_workflow_masking.py --fail-on-new) treats a
    # continue-on-error with no ::warning as a NEW silent masker.
    assert "::warning" in timing["run"]


def test_failure_is_surfaced_as_a_warning_not_swallowed(job):
    timing = _step(job, "tools/time_full_suite.py")
    run = timing["run"]
    assert "rc=${PIPESTATUS[0]}" in run, "the pytest/tool exit code must be captured past tee"
    assert 'if [ "$rc" -ne 0 ]' in run
    assert "exit 0" in run, "the step must end green: the verdict belongs to the summary"


def test_it_cannot_cancel_or_block_the_guards_workflow(workflow, job):
    prefs = workflow["concurrency"]
    assert prefs["group"] == "full-suite-timing"
    assert prefs["cancel-in-progress"] is False
    guards = yaml.safe_load(GUARDS.read_text(encoding="utf-8"))
    guards_group = guards["concurrency"]["group"]
    assert prefs["group"] != guards_group


def test_hard_stop_sits_inside_the_job_timeout(job):
    assert job["timeout-minutes"] >= 30
    assert job["timeout-minutes"] * 60 > 1500
    timing = _step(job, "tools/time_full_suite.py")
    assert "timeout 1500" in timing["run"]


# --- it measures what CI actually has -------------------------------------- #
def test_requirements_are_installed_before_the_run(job):
    installs = [s for s in _steps(job) if "-r requirements.txt" in str(s.get("run", ""))]
    assert installs, "without requirements.txt the run measures a broken environment"
    timing = _step(job, "tools/time_full_suite.py")
    assert _steps(job).index(installs[0]) < _steps(job).index(timing)


def test_the_tool_is_invoked_with_the_published_outputs(job):
    run = _step(job, "tools/time_full_suite.py")["run"]
    assert "--target tests/" in run
    assert "--budget-seconds" in run
    assert "--json full_suite_timing.json" in run
    assert "--markdown-file full_suite_timing_summary.md" in run
    assert '--summary-file "$GITHUB_STEP_SUMMARY"' in run
    assert "tee full_suite_timing.log" in run


def test_the_workflow_prints_the_summary_into_its_own_log(job):
    publish = _step(job, "Publish the measurement")
    assert publish.get("if") == "always()"
    # $GITHUB_STEP_SUMMARY is a PER-STEP file: a later step's copy is empty, which
    # is what run 48003845131 printed ("job summary now: 1945 bytes" in the timing
    # step, then a bare section header here). Read the tool's own copy instead.
    assert "full_suite_timing_summary.md" in publish["run"]
    assert 'cat "$GITHUB_STEP_SUMMARY"' not in publish["run"]


def test_action_pins_meet_the_fleet_floor():
    text = WORKFLOW.read_text(encoding="utf-8")
    pins = re.findall(r"uses:\s*['\"]?([\w.-]+/[\w.-]+)@v(\d+)", text)
    checked = [(slug, int(major)) for slug, major in pins if slug in FLOOR]
    assert checked, "no fleet-tracked action found; did the workflow stop using actions?"
    below = [(s, m) for s, m in checked if m < FLOOR[s]]
    assert not below, f"pins below the fleet floor: {below}"


# --- the green path is untouched ------------------------------------------- #
def test_the_artifact_upload_covers_both_published_outputs(job):
    upload = _step(job, "actions/upload-artifact")
    assert "full_suite_timing.log" in str(upload["with"]["path"])
    assert "full_suite_timing.json" in str(upload["with"]["path"])
    assert upload.get("if") == "always()"


def test_guards_still_run_their_ten_files_and_the_measurement():
    guards = yaml.safe_load(GUARDS.read_text(encoding="utf-8"))
    job = guards["jobs"]["consistency-guards"]
    assert len(job["env"]["GUARD_FILES"].split()) == 11
    assert any("pytest $GUARD_FILES" in str(s.get("run", "")) for s in job["steps"])
    assert any("--collect-only tests/" in str(s.get("run", "")) for s in job["steps"])
