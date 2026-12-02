"""Regression tests for the Rise of the Claw pages-artifact visibility step.

Run 46806143971 failed in "Wait for the pages artifact to be addressable": all
15 polls got HTTP 403 'API rate limit exceeded' from the shared GH_PAT, gh left
the JSON error body on stdout, `n` therefore held `{"message":...}`, and
`[ "$n" -ge 1 ]` died with `[: { : integer expected` — a false deploy failure
after a successful artifact upload.

These tests pin the fix:

* the step authenticates with the repo-scoped `${{ github.token }}`, never with
  `secrets.GH_PAT`;
* a JSON 403 body can never become the count (the poll reports it as a retryable
  rate limit and eventually fails loudly instead of blowing up on `[`);
* a valid `1` is accepted and the step exits 0;
* transient zeros are retried and a later `1` succeeds;
* exactly one deploy-pages call remains.
"""

import os
import shutil
import stat
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW_PATH = ROOT / ".github" / "workflows" / "deploy-riseoftheclaw.yml"
STEP_NAME = "Wait for the pages artifact to be addressable"

BASH = shutil.which("bash")


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _workflow():
    return yaml.safe_load(WORKFLOW_PATH.read_text(encoding="utf-8"))


def _steps():
    return _workflow()["jobs"]["deploy"]["steps"]


def _artifact_step():
    matches = [s for s in _steps() if s.get("name") == STEP_NAME]
    assert len(matches) == 1, f"expected exactly one {STEP_NAME!r} step, found {len(matches)}"
    return matches[0]


def _run_block():
    script = _artifact_step().get("run")
    assert script, "artifact visibility step has no inline run block"
    return script.replace("\r\n", "\n")


FAKE_GH = textwrap.dedent(
    """\
    #!/usr/bin/env bash
    # Stub for `gh`: replays scripted responses in $FAKE_GH_SEQ_DIR.
    dir="$FAKE_GH_SEQ_DIR"
    counter="$dir/counter"
    n=$(( $(cat "$counter" 2>/dev/null || echo 0) + 1 ))
    echo "$n" > "$counter"
    last=$(for f in "$dir"/*.out; do b=${f##*/}; echo "${b%.out}"; done | sort -n | tail -1)
    if [ -n "$last" ] && [ "$n" -gt "$last" ]; then n=$last; fi
    if [ -f "$dir/$n.out" ]; then cat "$dir/$n.out"; fi
    if [ -f "$dir/$n.err" ]; then cat "$dir/$n.err" >&2; fi
    if [ -f "$dir/$n.rc" ]; then exit "$(cat "$dir/$n.rc")"; fi
    exit 0
    """
)


def _run_poll(seq, max_attempts=3, budget=60):
    """Execute the workflow's run block against a scripted fake `gh`.

    `seq` is a list of (stdout, stderr, exit_code) tuples, one per call.
    """
    if BASH is None:
        pytest.skip("bash not available")

    tmp = Path(_mkdtemp())
    bindir = tmp / "bin"
    bindir.mkdir()
    gh = bindir / "gh"
    gh.write_text(FAKE_GH, encoding="utf-8", newline="\n")
    gh.chmod(gh.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)

    seqdir = tmp / "seq"
    seqdir.mkdir()
    for i, (out, err, rc) in enumerate(seq, start=1):
        (seqdir / f"{i}.out").write_text(out, encoding="utf-8", newline="\n")
        if err:
            (seqdir / f"{i}.err").write_text(err, encoding="utf-8", newline="\n")
        (seqdir / f"{i}.rc").write_text(str(rc), encoding="utf-8", newline="\n")

    script = tmp / "step.sh"
    script.write_text(_run_block(), encoding="utf-8", newline="\n")

    env = dict(os.environ)
    env.update(
        {
            "PATH": str(bindir) + os.pathsep + env.get("PATH", ""),
            "FAKE_GH_SEQ_DIR": str(seqdir),
            "GITHUB_REPOSITORY": "eltonaguiar/findtorontoevents_antigravity.ca",
            "GITHUB_RUN_ID": "46806143971",
            "RUNNER_TEMP": str(tmp),
            "ARTIFACT_MAX_ATTEMPTS": str(max_attempts),
            "ARTIFACT_BUDGET_SECONDS": str(budget),
            "ARTIFACT_SLEEP_SECONDS": "0",
            "GH_TOKEN": "fake-token-not-a-secret",
        }
    )
    # Mirror the runner's bash invocation exactly: GitHub runs `bash -e -o pipefail`.
    proc = subprocess.run(
        [BASH, "--noprofile", "--norc", "-e", "-o", "pipefail", str(script)],
        capture_output=True,
        text=True,
        env=env,
        cwd=str(tmp),
        timeout=120,
    )
    return proc.returncode, proc.stdout + proc.stderr


def _mkdtemp():
    import tempfile

    return tempfile.mkdtemp(prefix="artifact-poll-test-", dir=os.environ.get("TMPDIR") or None)


RATE_LIMIT_403 = (
    '{"message":"API rate limit exceeded for user ID 38769710. If you reach out to '
    'GitHub Support, please provide the following information: '
    'https://docs.github.com/rest/overview/resources-in-the-rest-api#rate-limiting",'
    '"documentation_url":"https://docs.github.com/rest/overview/resources-in-the-rest-api#rate-limiting"}'
)


# ---------------------------------------------------------------------------
# Static contract
# ---------------------------------------------------------------------------

def test_workflow_yaml_parses_and_keeps_one_deploy_pages_call():
    steps = _steps()
    deploys = [s for s in steps if str(s.get("uses", "")).startswith("actions/deploy-pages@")]
    assert len(deploys) == 1, "deploy-pages must be called exactly once"
    assert deploys[0].get("if") == "steps.artifact.outcome == 'success'"
    assert deploys[0].get("id") == "deployment"


def test_step_uses_repo_scoped_token_not_the_shared_pat():
    env = _artifact_step().get("env") or {}
    assert env.get("GH_TOKEN") == "${{ github.token }}", (
        "artifact polling must authenticate with the repo-scoped github.token; "
        "the shared GH_PAT's REST quota is spent by other workflows and turns a "
        "healthy upload into a 403 false failure"
    )
    assert "GH_PAT" not in str(env), "artifact polling must not use secrets.GH_PAT"


def test_old_masking_pattern_is_gone():
    script = _run_block()
    code = "\n".join(
        line for line in script.splitlines() if not line.lstrip().startswith("#")
    )
    assert "|| echo 0" not in code, (
        "`... 2>/dev/null || echo 0` swallowed the gh error and let a JSON body "
        "become the count (run 46806143971)"
    )
    assert '2>"$ERR_FILE"' in code, "poll must capture gh stderr instead of discarding it"
    assert '[ "$n" -ge 1 ]' in code, "count comparison after integer validation is expected"


def test_run_block_is_valid_bash():
    if BASH is None:
        pytest.skip("bash not available")
    proc = subprocess.run(
        [BASH, "-n"], input=_run_block(), capture_output=True, text=True, timeout=60
    )
    assert proc.returncode == 0, f"bash -n failed: {proc.stderr}"


# ---------------------------------------------------------------------------
# Shell simulation
# ---------------------------------------------------------------------------

def test_json_403_body_never_becomes_the_count():
    """The exact failure: JSON on stdout must be treated as a retryable 403."""
    rc, log = _run_poll([(RATE_LIMIT_403, "", 1)] * 3, max_attempts=3)

    assert "integer expected" not in log, (
        f"a JSON error body reached the `[` test again:\n{log}"
    )
    assert rc == 1, f"exhausted budget must fail loudly, got rc={rc}\n{log}"
    assert "rate limit exceeded" in log.lower(), log
    assert "no 'github-pages' artifact visible" in log, log
    assert log.count("attempt") >= 3, f"expected 3 retries, log:\n{log}"


def test_json_403_with_zero_exit_still_rejected():
    """Even if gh exits 0, a JSON body must not be read as a count."""
    rc, log = _run_poll([(RATE_LIMIT_403, "", 0)], max_attempts=1)
    assert rc == 1, log
    assert "integer expected" not in log
    assert "not an integer" in log or "rate limit" in log.lower(), log


def test_valid_one_is_accepted():
    rc, log = _run_poll([("1", "", 0)])
    assert rc == 0, log
    assert "1 'github-pages' artifact(s) visible" in log
    assert "artifact is addressable; deploying" in log


def test_transient_zeros_then_one_succeeds():
    rc, log = _run_poll([("0", "", 0), ("0", "", 0), ("1", "", 0)])
    assert rc == 0, log
    assert "attempt 3/3: 1 'github-pages' artifact(s) visible" in log


def test_budget_is_honoured_before_failing():
    rc, log = _run_poll([(RATE_LIMIT_403, "", 1)], max_attempts=15, budget=0)
    assert rc == 1, log
    assert "within the 0s budget" in log, log
