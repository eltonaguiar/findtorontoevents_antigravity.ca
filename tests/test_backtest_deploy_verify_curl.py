"""The report-only "Verifying deployments..." loop in backtest-and-deploy.yml.

Run 52591106620 (2026-12-29 18:57Z) failed with `exit code 28` after three of
four URLs printed 200: the loop runs under `bash -e` and its bare `curl` had no
timeout, so one hanging URL (the riseoftheclaw live_competition.json endpoint)
failed the whole deploy job.

These tests extract the step's `run` block from the workflow YAML itself and
drive it with a stub `curl`, so they test the edited text, not a copy.
"""
from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest
import yaml

REPO = Path(__file__).resolve().parents[1]
WORKFLOW = REPO / ".github" / "workflows" / "backtest-and-deploy.yml"

STUB_CURL = r"""#!/usr/bin/env bash
for a in "$@"; do :; done
IFS=, read -ra CODES <<< "${STUB_CODES:?}"
n=$(cat "${STUB_COUNTER:?}" 2>/dev/null || echo 0)
n=$((n + 1)); echo "$n" > "$STUB_COUNTER"
i=$(( n > ${#CODES[@]} ? ${#CODES[@]} - 1 : n - 1 ))
entry="${CODES[$i]}"
code="${entry%%:*}"
rc=0
case "$entry" in *:*) rc="${entry##*:}";; esac
printf '%s' "$code"
exit "$rc"
"""


def _verify_step() -> dict:
    doc = yaml.safe_load(WORKFLOW.read_text())
    for job in doc.get("jobs", {}).values():
        for step in job.get("steps", []) or []:
            if "Verifying deployments" in str(step.get("run", "")):
                return step
    raise AssertionError("the 'Verifying deployments...' step is gone from backtest-and-deploy.yml")


@pytest.fixture()
def run_loop(tmp_path):
    step = _verify_step()
    script = tmp_path / "verify_deployments.sh"
    script.write_text(step["run"])

    bindir = tmp_path / "bin"
    bindir.mkdir()
    (bindir / "curl").write_text(STUB_CURL)
    (bindir / "curl").chmod(0o755)
    counter = tmp_path / "counter"

    def _run(codes: str):
        env = {**os.environ, "PATH": f"{bindir}:{os.environ['PATH']}",
               "STUB_CODES": codes, "STUB_COUNTER": str(counter)}
        counter.write_text("0")
        return subprocess.run(["bash", "-e", str(script)], capture_output=True,
                               text=True, env=env)

    return _run


def test_step_is_valid_bash():
    proc = subprocess.run(["bash", "-n"], input=_verify_step()["run"],
                           capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr


def test_every_curl_is_bounded():
    run = _verify_step()["run"]
    curl_lines = [ln for ln in run.splitlines() if "curl " in ln]
    assert curl_lines, "no curl call found in the verify step"
    joined = "\n".join(run.splitlines())
    assert "--max-time" in joined
    assert "--connect-timeout" in joined


def test_all_200_reports_each_url(run_loop):
    proc = run_loop("200,200,200,200")
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert proc.stdout.count("(200)") == 4
    assert "kimi-claw" in proc.stdout and "live_competition.json" in proc.stdout


def test_one_hanging_endpoint_does_not_fail_the_loop(run_loop):
    """The 52591106620 regression: curl exit 28 on the 4th URL killed the job."""
    proc = run_loop("200,200,200,000:28")
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "live_competition.json (curl-exit-28)" in proc.stdout
    assert proc.stdout.count("(200)") == 3


def test_curl_failure_mid_loop_still_checks_the_rest(run_loop):
    proc = run_loop("200,000:28,200,200")
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "(curl-exit-28)" in proc.stdout
    assert proc.stdout.count("(200)") == 3


def test_all_hanging_still_finishes(run_loop):
    proc = run_loop("000:28,000:28,000:28,000:28")
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert proc.stdout.count("(curl-exit-28)") == 4