"""Exit status and marker of the 'Capture Pinnacle close' workflow step.

The step runs under the runner's default `bash -e {0}`. On main it did:

    python3 ...pinnacle_closing_capture.py $ARGS     # rc=4 aborts HERE under -e
    CAPTURE_RC=$?
    ...
    if [ "$CAPTURE_RC" = "4" ]; then echo "::error title=CAPTURE_LOST_DB_UNREACHABLE::..."; exit 4; fi

so a capture that preserved closing lines (exit 4) failed the step without ever
printing its marker, and the stats check below it never ran. These tests run the
real `run:` block from the workflow under `bash --noprofile --norc -e -c` with a
stubbed python3 and pin the intended precedence: 4 (with marker) -> stats -> capture.
"""

import os
import subprocess
import tempfile
import textwrap

import pytest
import yaml

_REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_WORKFLOW = os.path.join(_REPO, ".github", "workflows", "sports-clv-closing-capture.yml")


def _capture_step_run() -> str:
    doc = yaml.safe_load(open(_WORKFLOW, encoding="utf-8"))
    for step in doc["jobs"]["capture"]["steps"]:
        if step.get("name") == "Capture Pinnacle close":
            return step["run"]
    raise AssertionError("the 'Capture Pinnacle close' step is gone from the workflow")


def _run_step(capture_rc: int, stats_rc: int):
    run = _capture_step_run()
    d = tempfile.mkdtemp()
    os.makedirs(os.path.join(d, "bin"))
    stub = os.path.join(d, "bin", "python3")
    with open(stub, "w", encoding="utf-8") as fh:
        fh.write(textwrap.dedent("""\
            #!/usr/bin/env bash
            if [[ "$*" == *pinnacle_closing_capture.py* ]]; then exit "${STUB_CAPTURE_RC:-0}"; fi
            cat >/dev/null
            exit "${STUB_STATS_RC:-0}"
        """))
    os.chmod(stub, 0o755)
    env = dict(os.environ,
               PATH=os.path.join(d, "bin") + ":" + os.environ["PATH"],
               LOOK_AHEAD="15", REPORT_ONLY="false", SPORTS_DB_PASS="p",
               STUB_CAPTURE_RC=str(capture_rc), STUB_STATS_RC=str(stats_rc))
    return subprocess.run(["bash", "--noprofile", "--norc", "-e", "-c", run],
                          cwd=d, env=env, capture_output=True, text=True)


@pytest.mark.parametrize("capture_rc,stats_rc,expected", [
    (4, 0, 4),   # preserved lines: fail with the dedicated marker
    (5, 0, 5),   # unreadable credit meter: fail closed, nothing spent
    (5, 1, 5),   # unreadable credit meter outranks a failing stats check
    (0, 1, 1),   # stats check failure must fail the step
    (3, 0, 3),   # capture's own failure is kept
    (3, 1, 1),   # stats runs even when the capture failed, and is reported
    (0, 0, 0),   # clean run
])
def test_capture_step_exit_precedence(capture_rc, stats_rc, expected):
    p = _run_step(capture_rc, stats_rc)
    assert p.returncode == expected, p.stdout + p.stderr


def test_preserved_capture_prints_its_marker():
    p = _run_step(capture_rc=4, stats_rc=0)
    assert "CAPTURE_LOST_DB_UNREACHABLE" in (p.stdout + p.stderr)


def test_unreadable_meter_prints_its_marker():
    """Exit 5 alone is not enough: the log must say why nothing was captured."""
    p = _run_step(capture_rc=5, stats_rc=0)
    assert "CREDIT_METER_UNREADABLE" in (p.stdout + p.stderr)
