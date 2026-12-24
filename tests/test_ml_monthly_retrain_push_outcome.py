"""ml-monthly-retrain: a month of retraining must not be dropped silently.

Evidence (2026-12-24)
---------------------
`.github/workflows/ml-monthly-retrain.yml` ends with `Commit retrained models`:

    for i in 1 2 3; do
      bash .github/scripts/safe_push.sh && break
      sleep $((i * 10))
    done

There is **no outcome check at all**. `safe_push.sh` exits 1 when all of its own
retries fail, but the loop's last command is `sleep`, so the step - and therefore
the whole run - finishes with status 0. A full monthly retrain
(`ml_battleground` + `mercury2` + `ml_crypto_predictor`, up to 150 min of the
180 min cap) would be computed, committed locally, and thrown away while the run
reported success. The last schedule run is 2026-12-01 04:57Z, so nobody has hit
it yet; next attempt is 2027-01-01 04:51Z.

The loss was silent twice over: the only notification step was gated on
`vars.DISCORD_ENABLED == 'true'`, and that variable is not set on this repo (13
repo variables, none of them it), while the secret it posts to,
`DISCORD_WEBHOOK_URL`, is also absent from the repo's secrets. So the gate was
false every month and the run told nobody anything, success or failure.

This is the same class already fixed for `refresh-top-movies` (2026-12-10),
analyst-tracker (#2600) and 2hour_challenge (#2625): a run that produced output
must fail loudly if the output never reached main.

What this module enforces
-------------------------
1. Behavioural: the step's actual `run:` script is executed by a real `bash -e`
   against a fake `git` and a fake `safe_push.sh`, so the assertions are about
   what the shell does, not about text that happens to be in the file.
   - all three pushes fail -> the step must exit non-zero and say what was lost
   - nothing staged        -> exit 0 with a named warning (not a failure)
   - push verified         -> exit 0 and the sha is shown as on origin/main
   - push unverified       -> exit 0 but a named warning, because
     `safe_push.sh` claiming success is not proof the commit landed
2. Structural: the notification step is unconditional (`if: always()`), records
   the outcome in the job summary, and no longer depends on an unset variable to
   exist.
"""
from __future__ import annotations

import os
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github" / "workflows" / "ml-monthly-retrain.yml"

JOB = "full-retrain"
COMMIT_STEP = "Commit retrained models"
NOTIFY_STEP = "Notification"

LOCAL_SHA = "1111111111111111111111111111111111111111"
REMOTE_SHA = "2222222222222222222222222222222222222222"

# A `git` that only knows the subcommands the commit step uses. Behaviour is
# driven by the environment so one fixture serves every scenario.
FAKE_GIT = textwrap.dedent(
    """\
    #!{python}
    import os, sys
    args = sys.argv[1:]

    def flag(name, default):
        return os.environ.get(name, default)

    if not args:
        sys.exit(0)
    cmd = args[0]

    if cmd == "config":
        sys.exit(0)
    if cmd == "add":
        sys.exit(0)
    if cmd == "commit":
        sys.exit(0)
    if cmd == "fetch":
        sys.exit(0)
    if cmd == "diff":
        # --staged --quiet: exit 0 means "nothing staged".
        sys.exit(0 if flag("FAKE_NOTHING_STAGED", "0") == "1" else 1)
    if cmd == "rev-parse":
        ref = args[1] if len(args) > 1 else "HEAD"
        if ref == "origin/main":
            remote = flag("FAKE_REMOTE_SHA", "")
            if not remote:
                sys.exit(1)
            print(remote)
            sys.exit(0)
        print(flag("FAKE_LOCAL_SHA", "{local}"))
        sys.exit(0)
    if cmd == "merge-base":
        # --is-ancestor A B
        if len(args) == 4 and args[1] == "--is-ancestor":
            a, b = args[2], args[3]
            sys.exit(0 if a == b else 1)
        sys.exit(1)
    sys.exit(0)
    """
).format(python=sys.executable, local=LOCAL_SHA)


@pytest.fixture(scope="module")
def workflow() -> dict:
    return yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def job(workflow: dict) -> dict:
    return workflow["jobs"][JOB]


def _step(job: dict, name: str) -> dict:
    for step in job["steps"]:
        if step.get("name") == name:
            return step
    raise AssertionError(f"step {name!r} is missing from the workflow")


def _run_commit_step(tmp_path: Path, *, push_ok: bool, nothing_staged: bool, remote_sha: str):
    script = _step(yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))["jobs"][JOB], COMMIT_STEP)["run"]

    bindir = tmp_path / "bin"
    bindir.mkdir()
    git = bindir / "git"
    git.write_text(FAKE_GIT, encoding="utf-8")
    git.chmod(0o755)

    # The step's retry loop sleeps 10s, 20s, 30s between pushes. Shadow `sleep`
    # rather than edit the script, so the shell still runs the real control flow
    # but CI does not pay 60s of wall clock for one assertion.
    (bindir / "sleep").write_text("#!/usr/bin/env bash\nexit 0\n", encoding="utf-8")
    (bindir / "sleep").chmod(0o755)

    scripts = tmp_path / ".github" / "scripts"
    scripts.mkdir(parents=True)
    (scripts / "safe_push.sh").write_text(
        "#!/usr/bin/env bash\nexit %d\n" % (0 if push_ok else 1), encoding="utf-8"
    )
    (scripts / "safe_push.sh").chmod(0o755)

    env = {
        **os.environ,
        "PATH": f"{bindir}{os.pathsep}{os.environ.get('PATH', '')}",
        "GITHUB_STEP_SUMMARY": str(tmp_path / "summary.md"),
        "FAKE_LOCAL_SHA": LOCAL_SHA,
        "FAKE_REMOTE_SHA": remote_sha,
        "FAKE_NOTHING_STAGED": "1" if nothing_staged else "0",
    }
    proc = subprocess.run(
        ["bash", "-e", "-c", script],
        cwd=tmp_path,
        env=env,
        text=True,
        capture_output=True,
        timeout=120,
    )
    summary = tmp_path / "summary.md"
    return proc, (summary.read_text(encoding="utf-8") if summary.exists() else "")


# ---------------------------------------------------------------------------
# 1. Behaviour
# ---------------------------------------------------------------------------


def test_failed_push_fails_the_step_and_names_the_loss(tmp_path):
    """The bug: three failed pushes used to exit 0 and drop the month's models."""
    proc, summary = _run_commit_step(
        tmp_path, push_ok=False, nothing_staged=False, remote_sha=""
    )
    assert proc.returncode != 0, (
        "a retrain whose push failed all 3 times exited 0, so the run reports "
        f"success with the models discarded\nstdout:\n{proc.stdout}\nstderr:\n{proc.stderr}"
    )
    combined = proc.stdout + proc.stderr + summary
    assert "::error" in combined
    assert LOCAL_SHA in combined, "the dropped local sha is not named anywhere"
    assert "PUSH_FAILED" in summary


def test_nothing_staged_is_a_named_warning_not_a_failure(tmp_path):
    proc, summary = _run_commit_step(
        tmp_path, push_ok=True, nothing_staged=True, remote_sha=LOCAL_SHA
    )
    assert proc.returncode == 0, proc.stderr
    combined = proc.stdout + proc.stderr + summary
    assert "NOTHING_TO_COMMIT" in summary
    assert "::warning" in combined
    assert "::error" not in combined


def test_verified_push_reports_the_sha_on_main(tmp_path):
    proc, summary = _run_commit_step(
        tmp_path, push_ok=True, nothing_staged=False, remote_sha=LOCAL_SHA
    )
    assert proc.returncode == 0, proc.stderr
    assert "push verified" in summary
    assert "::error" not in proc.stdout + proc.stderr


def test_push_that_cannot_be_proven_on_main_warns(tmp_path):
    """safe_push.sh exiting 0 is a claim; only origin/main settles it."""
    proc, summary = _run_commit_step(
        tmp_path, push_ok=True, nothing_staged=False, remote_sha=REMOTE_SHA
    )
    assert proc.returncode == 0, proc.stderr
    combined = proc.stdout + proc.stderr + summary
    assert "push unverified" in combined
    assert "::warning" in combined
    assert "PUSH_UNVERIFIED" in summary


# ---------------------------------------------------------------------------
# 2. Structure
# ---------------------------------------------------------------------------


def test_commit_step_checks_the_push_outcome(job):
    run = _step(job, COMMIT_STEP)["run"]
    assert "pushed=1" in run and "pushed" in run.split("if", 1)[-1], (
        "the safe_push.sh loop still has no outcome check"
    )
    assert "exit 1" in run, "a failed push must fail the step"


def test_notify_step_is_unconditional_and_records_the_outcome(job):
    step = _step(job, NOTIFY_STEP)
    cond = str(step.get("if", ""))
    assert "always()" in cond, "the outcome is not recorded when the job fails"
    assert "DISCORD_ENABLED == 'true'" not in cond, (
        "the only notification is still gated on a variable this repo does not set"
    )
    assert "GITHUB_STEP_SUMMARY" in step["run"]


def test_old_unchecked_push_loop_is_gone():
    """Guard against a revert to the exact shape that lost the models."""
    text = WORKFLOW.read_text(encoding="utf-8")
    assert "bash .github/scripts/safe_push.sh && break" not in text
