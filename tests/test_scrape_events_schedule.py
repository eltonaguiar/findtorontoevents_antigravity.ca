"""Execute the real scrape gate without scraping or contacting GitHub."""

import json
import os
from pathlib import Path
import shutil
import subprocess

import pytest
import yaml


WORKFLOW = Path(__file__).resolve().parents[1] / ".github/workflows/scrape-events.yml"


@pytest.fixture
def gate_runner(tmp_path):
    gate = yaml.safe_load(WORKFLOW.read_text())["jobs"]["gate"]
    clock = next(step for step in gate["steps"] if step.get("id") == "clock")
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    date = bin_dir / "date"
    date.write_text(
        f'#!/bin/sh\nexec "{shutil.which("date")}" --date="$EXECUTION_AT" "$@"\n'
    )
    date.chmod(0o755)
    gh = bin_dir / "gh"
    gh.write_text(
        """#!/bin/sh
set -eu
echo "$*" >> "$API_CALLS"
test "$*" = "api repos/test/events/actions/runs/123 --jq .created_at"
test "$GITHUB_EVENT_NAME" = schedule
if [ "$API_FAIL" = 1 ]; then echo "metadata unavailable" >&2; exit 1; fi
printf '%s\\n' "$CREATED_AT"
"""
    )
    gh.chmod(0o755)

    def run(event, cron, created_at, execution_at, api_fail=False):
        event_path = tmp_path / "event.json"
        event_path.write_text(json.dumps({"schedule": cron} if cron else {}))
        output = tmp_path / "output"
        calls = tmp_path / "api-calls"
        env = dict(
            os.environ,
            PATH=str(bin_dir) + os.pathsep + os.environ["PATH"],
            GITHUB_EVENT_NAME=event, GITHUB_EVENT_PATH=str(event_path),
            GITHUB_REPOSITORY="test/events", GITHUB_RUN_ID="123",
            GITHUB_OUTPUT=str(output), CREATED_AT=created_at,
            EXECUTION_AT=execution_at, API_CALLS=str(calls),
            API_FAIL=str(int(api_fail)),
        )
        result = subprocess.run(
            ["bash", "-e", "-o", "pipefail", "-c", clock["run"]],
            env=env, text=True, capture_output=True, timeout=10,
        )
        return result, output.read_text() if output.exists() else "", calls.exists()

    return run


@pytest.mark.parametrize("cron,created_at,execution_at,expected", [
    ("58 4 * * *", "2026-12-02T04:58:00Z", "2026-12-02T05:05:00Z", "yes"),
    ("58 3 * * *", "2026-07-02T03:58:00Z", "2026-07-02T04:05:00Z", "yes"),
    ("58 3 * * *", "2026-12-02T03:58:00Z", "2026-12-02T04:58:00Z", "no"),
    ("58 4 * * *", "2026-07-02T04:58:00Z", "2026-07-03T03:58:00Z", "no"),
    # Queue across the DST transition: use the occurrence's offset, not execution's.
    ("58 4 * * *", "2026-03-08T05:03:00Z", "2026-03-08T07:05:00Z", "yes"),
    ("58 3 * * *", "2026-11-01T04:02:00Z", "2026-11-01T07:05:00Z", "yes"),
    # More than 24h queued: do not infer the original date from the execution clock.
    ("58 3 * * *", "2026-11-01T04:02:00Z", "2026-11-03T05:05:00Z", "yes"),
])
def test_scheduled_occurrence_selects_season(
    gate_runner, cron, created_at, execution_at, expected,
):
    result, output, _ = gate_runner("schedule", cron, created_at, execution_at)
    assert result.returncode == 0, result.stdout + result.stderr
    assert output == f"run={expected}\n", result.stdout


def test_manual_dispatch_bypasses_time_and_metadata(gate_runner):
    result, output, called = gate_runner(
        "workflow_dispatch", "", "", "2026-12-02T17:00:00Z", api_fail=True,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert output == "run=yes\n"
    assert not called


def test_metadata_failure_is_not_a_successful_skip(gate_runner):
    result, output, _ = gate_runner(
        "schedule", "58 4 * * *", "", "2026-12-02T05:05:00Z", api_fail=True,
    )
    assert result.returncode != 0
    assert output == ""


def test_unknown_cron_is_not_a_successful_skip(gate_runner):
    result, output, _ = gate_runner(
        "schedule", "0 0 * * *", "2026-12-02T00:00:00Z", "2026-12-02T05:05:00Z",
    )
    assert result.returncode != 0
    assert output == ""
