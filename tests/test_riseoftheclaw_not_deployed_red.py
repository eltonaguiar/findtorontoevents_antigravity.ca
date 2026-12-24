"""A total Rise of the Claw deploy failure must red the run; a partial one must not.

`torontoevent-deploy-riseoftheclaw.yml` runs two FTP legs:

  * `Deploy to torontoevent.net via FTP`  -> `continue-on-error: true`, outcome `mirror`
  * `Deploy to findtorontoevents.ca ...`  -> outcome `primary`

The mirror leg's `continue-on-error` was deliberate: one host flaking must not
suppress the other's publish. What was NOT deliberate is that its "Verify
deployment" step judged the deploy only by HTTP status codes. A fresh 200 means
the host is serving SOMETHING - while both FTP legs fail it is serving the
previous run's files - so two dead legs still ended the run SUCCESS with a single
`::warning title=mirror partially live` line, and a dead deploy was invisible to
everything that reads run conclusions (2026-12-24, card Home-120; of 19 scheduled
torontoevent.net workflows this was the only silent host leg).

The fix keys off the step outcomes instead of the 200s: neither leg `success` is
an `::error` plus a non-zero step exit; exactly one leg live keeps today's green
run and the unchanged partial warning.

These tests execute the step's own shell against stubbed `curl`/`sleep`, so the
assertions follow the real block if it is edited, and a plain grep pins the two
annotation tokens other tooling reads.
"""
from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest
import yaml

REPO = Path(__file__).resolve().parents[1]
WORKFLOW = REPO / ".github" / "workflows" / "torontoevent-deploy-riseoftheclaw.yml"
STEP = "Verify deployment"
PARTIAL_WARNING = "::warning title=mirror partially live::mirror_deployed=${MIRROR_OUTCOME} mirror_live=$mirror_ok/5"
NOT_DEPLOYED_ERROR = "::error title=riseoftheclaw not deployed::"


def _verify_step() -> dict:
    data = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
    steps = data["jobs"]["deploy"]["steps"]
    step = next((s for s in steps if s.get("name") == STEP), None)
    assert step is not None, f"step {STEP!r} is gone from the workflow"
    return step


RUN_ID = "999000111"

# Injected before the step body rather than into the process environment: a WSL
# `bash` (this box) does not inherit Windows env vars, and shell functions also
# shadow the real curl/sleep/python without needing executable stubs on PATH.
# Every host is stubbed "healthy": 200 for each probe, this run's stamp for the
# -fsS fetch - i.e. the state that used to hide a fully dead deploy.
PREAMBLE = f"""\
export PRIMARY_OUTCOME=__PRIMARY__
export MIRROR_OUTCOME=__MIRROR__
export GITHUB_RUN_ID={RUN_ID}
export GITHUB_RUN_NUMBER=4242
export MIRROR_HTTP_CODE=__MIRROR_HTTP__
curl() {{
  case "$*" in
    *'-w %{{http_code}}'*)
      case "$*" in
        *torontoevent.net*) echo "$MIRROR_HTTP_CODE" ;;
        *) echo 200 ;;
      esac ;;
    *) echo '{{"run_id": "'"$GITHUB_RUN_ID"'"}}' ;;
  esac
  return 0
}}
sleep() {{ :; }}
python() {{ cat >/dev/null 2>&1 || true; echo "$GITHUB_RUN_ID"; }}
"""


@pytest.fixture()
def run_verify(tmp_path):
    """Execute the Verify step body against the stubs above."""
    script = _verify_step()["run"]

    def _run(primary: str, mirror: str, mirror_http: str = "200") -> subprocess.CompletedProcess:
        """mirror_http=200 means both hosts serve the new build; anything else
        (e.g. 000) simulates the mirror serving nothing this run."""
        body = (
            PREAMBLE.replace("__PRIMARY__", primary)
            .replace("__MIRROR__", mirror)
            .replace("__MIRROR_HTTP__", mirror_http)
            + script
        ).replace("\r\n", "\n")
        # Bytes, not text: a Windows host would translate the LF script to CRLF
        # on the way into the pipe, which bash reads as part of the syntax.
        # GitHub's default shell for `run: |` on Linux: bash -e -o pipefail.
        proc = subprocess.run(
            ["bash", "-eo", "pipefail", "-s"],
            input=body.encode(), cwd=tmp_path, capture_output=True, timeout=180,
        )
        return subprocess.CompletedProcess(
            proc.args, proc.returncode,
            proc.stdout.decode("utf-8", "replace"), proc.stderr.decode("utf-8", "replace"),
        )

    return _run


def test_both_legs_failed_reds_the_run(run_verify):
    """The regression: every probe returns 200 (last run's files), yet nothing deployed."""
    proc = run_verify(primary="failure", mirror="failure")
    assert proc.returncode != 0, (
        "the run stayed green with neither FTP host accepting this run's files\n"
        + proc.stdout + proc.stderr
    )
    assert NOT_DEPLOYED_ERROR in proc.stdout
    # Existing diagnostics must still print; the flag is honoured last.
    assert "primary_deployed=failure" in proc.stdout
    assert "mirror_deployed=failure" in proc.stdout
    assert "primary_live: 4/4 dashboards" in proc.stdout, proc.stdout
    assert "mirror_live: 5/5 dashboards" in proc.stdout, proc.stdout


def test_one_leg_failed_stays_green_with_the_partial_warning(run_verify):
    """Primary live, mirror FTP dead and its pages answering 000: today's
    behaviour, warning wording unchanged."""
    proc = run_verify(primary="success", mirror="failure", mirror_http="000")
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert NOT_DEPLOYED_ERROR not in proc.stdout
    assert "::warning title=mirror partially live::mirror_deployed=failure mirror_live=0/5" in proc.stdout


def test_both_legs_live_is_green_and_silent(run_verify):
    proc = run_verify(primary="success", mirror="success")
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert NOT_DEPLOYED_ERROR not in proc.stdout
    assert "::warning title=mirror partially live::" not in proc.stdout


def test_one_leg_failed_with_its_pages_still_up_stays_green(run_verify):
    """Mirror FTP failed but the mirror still serves the PREVIOUS build (200s):
    still partial, still a warning, never the not-deployed error."""
    proc = run_verify(primary="success", mirror="failure")
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert NOT_DEPLOYED_ERROR not in proc.stdout


def test_the_two_annotation_tokens_are_pinned():
    """Other tooling and the operator read these exact strings."""
    text = WORKFLOW.read_text(encoding="utf-8")
    assert NOT_DEPLOYED_ERROR in text
    assert PARTIAL_WARNING in text
    # The gate must key off the step outcomes, not the HTTP probes.
    assert 'if [ "${PRIMARY_OUTCOME:-failure}" != "success" ] && [ "${MIRROR_OUTCOME:-failure}" != "success" ]; then' in text
