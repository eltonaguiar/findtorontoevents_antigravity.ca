"""weekly-strategy-scorecard: a failed prover or a failed push must not look like a scorecard.

Evidence (2026-12-24)
---------------------
`.github/workflows/weekly-strategy-scorecard.yml` carried two false-success paths, and
its sheet row has been stuck at ``PARTIAL_PUBLISH`` since 2026-12-11 for the first of
them:

1. ``python tools/strategy_prover/strategy_prover.py --all ... 2>&1 | tee prover_log.txt``
   reports **tee's** exit status, not the prover's. A prover that died on its first
   import still exited 0, and the very next command wrote
   ``updates/<date>-strategy-scorecard.md`` from a
   ``tools/data/strategy_prover_results.json`` that was never refreshed -- a scorecard
   that looks current and is computed from stale results.

2. The commit step ended with ``bash .github/scripts/safe_push.sh || echo "Push failed
   (non-fatal)"``. ``safe_push.sh`` exits 1 when all of its own retries fail, but nothing
   read it, so the week's scorecard was committed locally and thrown away while the run
   reported success. This is character-for-character the defect fixed in
   ``ml-monthly-retrain`` on 2026-12-24 (3faa70ae), and the same class as analyst-tracker
   (#2600), 2hour_challenge (#2625) and refresh-top-movies (2026-12-10).

What this module enforces
-------------------------
1. Behavioural: the real ``run:`` blocks are executed by a real ``bash -e`` against a
   stub prover and a fake ``git``/``safe_push.sh``, so the assertions are about what the
   shell does, not about text that happens to be in the file.
   - prover exits non-zero -> step fails, names the rc, publishes nothing
   - prover exits 0        -> step succeeds and the log is shown
   - all three pushes fail -> the commit step fails and names the dropped sha
   - push verified         -> exit 0 and the sha is reported on origin/main
   - nothing staged        -> exit 0 with a named warning, not a failure
2. Structural: no ``| tee`` on the prover line, no ``|| echo`` swallow on the push, and
   a ``pushed`` flag with a proven-ancestry check.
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
WORKFLOW = ROOT / ".github" / "workflows" / "weekly-strategy-scorecard.yml"

JOB = "scorecard"
GEN_STEP = "Generate scorecard"
COMMIT_STEP = "Commit scorecard"

LOCAL_SHA = "1111111111111111111111111111111111111111"
REMOTE_SHA = "2222222222222222222222222222222222222222"

# A `git` that only knows the subcommands the commit step uses.
FAKE_GIT = textwrap.dedent(
    """\
    #!{python}
    import os, sys
    args = sys.argv[1:]
    if not args:
        sys.exit(0)
    cmd = args[0]
    def flag(name, default):
        return os.environ.get(name, default)
    if cmd in ("config", "add", "commit", "fetch"):
        sys.exit(0)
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
        if len(args) == 4 and args[1] == "--is-ancestor":
            a, b = args[2], args[3]
            sys.exit(0 if a == b else 1)
        sys.exit(1)
    if cmd == "diff":
        sys.exit(0 if flag("FAKE_NOTHING_STAGED", "0") == "1" else 1)
    sys.exit(0)
    """
).format(python=sys.executable, local=LOCAL_SHA)


def _workflow() -> dict:
    return yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))


def _step(name: str) -> dict:
    for step in _workflow()["jobs"][JOB]["steps"]:
        if step.get("name") == name:
            return step
    raise AssertionError(f"step {name!r} is missing from the workflow")


def _bindir(tmp_path: Path) -> Path:
    bindir = tmp_path / "bin"
    bindir.mkdir(exist_ok=True)
    git = bindir / "git"
    git.write_text(FAKE_GIT, encoding="utf-8")
    git.chmod(0o755)
    # The push loop sleeps 10s/20s/30s; shadow sleep so CI pays none of it.
    (bindir / "sleep").write_text("#!/usr/bin/env bash\nexit 0\n", encoding="utf-8")
    (bindir / "sleep").chmod(0o755)
    return bindir


def _run_gen_step(tmp_path: Path, prover_rc: int):
    """Execute the real Generate-scorecard block with a stub prover."""
    script = _step(GEN_STEP)["run"]
    bindir = _bindir(tmp_path)

    tools = tmp_path / "tools" / "strategy_prover"
    tools.mkdir(parents=True, exist_ok=True)
    stub = tools / "strategy_prover.py"
    stub.write_text(
        textwrap.dedent(
            f"""\
            import pathlib, sys
            if "--all" in sys.argv:
                out = sys.argv[sys.argv.index("--output") + 1]
                if {prover_rc} == 0:
                    pathlib.Path(out).write_text('{{"ok": true}}', encoding="utf-8")
                print("prover: starting")
                sys.exit({prover_rc})
            print("# scorecard")
            """
        ),
        encoding="utf-8",
    )
    (tools / "drift_monitor.py").write_text(
        "import sys\nsys.exit(1)\n", encoding="utf-8"
    )

    env = {**os.environ, "PATH": f"{bindir}{os.pathsep}{os.environ.get('PATH', '')}"}
    proc = subprocess.run(
        ["bash", "-e", "-c", script],
        cwd=tmp_path,
        env=env,
        text=True,
        capture_output=True,
        timeout=120,
    )
    return proc, tmp_path


def _run_commit_step(tmp_path: Path, *, push_ok: bool, nothing_staged: bool, remote_sha: str):
    script = _step(COMMIT_STEP)["run"]
    bindir = _bindir(tmp_path)

    scripts = tmp_path / ".github" / "scripts"
    scripts.mkdir(parents=True, exist_ok=True)
    (scripts / "safe_push.sh").write_text(
        "#!/usr/bin/env bash\nexit %d\n" % (0 if push_ok else 1), encoding="utf-8"
    )
    (scripts / "safe_push.sh").chmod(0o755)
    for name in (
        "tools/data/strategy_prover_results.json",
    ):
        p = tmp_path / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("{}", encoding="utf-8")

    env = {
        **os.environ,
        "PATH": f"{bindir}{os.pathsep}{os.environ.get('PATH', '')}",
        "GITHUB_STEP_SUMMARY": str(tmp_path / "summary.md"),
        "FAKE_LOCAL_SHA": LOCAL_SHA,
        "FAKE_REMOTE_SHA": remote_sha,
        "FAKE_NOTHING_STAGED": "1" if nothing_staged else "0",
        "TOKEN_FOR_PUSH": "",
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
# 1. The prover's own exit code must survive the log
# ---------------------------------------------------------------------------


def test_a_failed_prover_fails_the_step_and_publishes_nothing(tmp_path):
    proc, tree = _run_gen_step(tmp_path, prover_rc=3)
    assert proc.returncode != 0, (
        "`python prover.py --all | tee log` reported tee's status, so a crashed prover "
        f"exited 0\nstdout:\n{proc.stdout}\nstderr:\n{proc.stderr}"
    )
    assert "::error" in proc.stdout + proc.stderr
    assert "strategy_prover_results.json was not refreshed" in proc.stdout + proc.stderr
    scorecards = list((tree / "updates").glob("*-strategy-scorecard.md")) if (tree / "updates").exists() else []
    assert scorecards == [], (
        "a scorecard was written from a prover run that failed: " f"{scorecards}"
    )


def test_a_healthy_prover_step_succeeds_and_shows_the_log(tmp_path):
    proc, tree = _run_gen_step(tmp_path, prover_rc=0)
    assert proc.returncode == 0, proc.stderr
    assert "prover: starting" in proc.stdout or "prover: starting" in proc.stderr
    assert "prover --all exit code: 0" in proc.stdout
    assert (tree / "tools/data/strategy_prover_results.json").exists()
    scorecards = list((tree / "updates").glob("*-strategy-scorecard.md"))
    assert len(scorecards) == 1, "the scorecard was not written on a healthy run"


def test_the_drift_monitor_stays_non_fatal_but_says_so(tmp_path):
    proc, _ = _run_gen_step(tmp_path, prover_rc=0)
    assert proc.returncode == 0, proc.stderr
    combined = proc.stdout + proc.stderr
    assert "::warning title=drift monitor::" in combined


# ---------------------------------------------------------------------------
# 2. The push outcome must be read and proven
# ---------------------------------------------------------------------------


def test_all_three_pushes_failing_fails_the_step_and_names_the_sha(tmp_path):
    proc, summary = _run_commit_step(
        tmp_path, push_ok=False, nothing_staged=False, remote_sha=""
    )
    assert proc.returncode != 0, (
        "the week's scorecard was committed and then discarded while the step "
        f"exited 0\nstdout:\n{proc.stdout}\nstderr:\n{proc.stderr}"
    )
    combined = proc.stdout + proc.stderr + summary
    assert "::error" in combined
    assert LOCAL_SHA in combined, "the dropped local sha is not named anywhere"
    assert "PUSH_FAILED" in summary


def test_a_verified_push_reports_the_sha_on_main(tmp_path):
    proc, summary = _run_commit_step(
        tmp_path, push_ok=True, nothing_staged=False, remote_sha=LOCAL_SHA
    )
    assert proc.returncode == 0, proc.stderr
    assert "push verified" in summary
    assert "::error" not in proc.stdout + proc.stderr


def test_a_push_that_cannot_be_proven_on_main_warns(tmp_path):
    proc, summary = _run_commit_step(
        tmp_path, push_ok=True, nothing_staged=False, remote_sha=REMOTE_SHA
    )
    assert proc.returncode == 0, proc.stderr
    combined = proc.stdout + proc.stderr + summary
    assert "push unverified" in combined
    assert "::warning" in combined
    assert "PUSH_UNVERIFIED" in summary


def test_nothing_staged_is_a_named_warning_not_a_failure(tmp_path):
    proc, summary = _run_commit_step(
        tmp_path, push_ok=True, nothing_staged=True, remote_sha=LOCAL_SHA
    )
    assert proc.returncode == 0, proc.stderr
    combined = proc.stdout + proc.stderr + summary
    assert "NOTHING_TO_COMMIT" in summary
    assert "::warning" in combined
    assert "::error" not in combined


# ---------------------------------------------------------------------------
# 3. Structure -- guard against a revert to either swallow
# ---------------------------------------------------------------------------


def test_the_prover_line_is_not_piped_into_tee():
    run = _step(GEN_STEP)["run"]
    prover_lines = [ln for ln in run.splitlines() if "strategy_prover.py --all" in ln]
    assert prover_lines, "the prover invocation moved; update this test"
    assert all("| tee" not in ln for ln in prover_lines), (
        "the prover's exit status is hidden behind tee again"
    )
    assert "PROVER_RC" in run and "exit \"$PROVER_RC\"" in run


def test_the_push_swallow_is_gone():
    # Comments in this workflow quote the old shape to explain the fix, so assert on
    # executable lines only.
    code = [
        ln for ln in WORKFLOW.read_text(encoding="utf-8").splitlines()
        if not ln.lstrip().startswith("#")
    ]
    text = "\n".join(code)
    assert "safe_push.sh || echo" not in text, (
        "a failed push can still exit 0 (`|| echo \"Push failed (non-fatal)\"`)"
    )


def test_the_commit_step_checks_the_push_outcome():
    run = _step(COMMIT_STEP)["run"]
    assert "pushed=1" in run
    assert "exit 1" in run, "a failed push must fail the step"
    assert "merge-base --is-ancestor" in run, (
        "safe_push.sh exiting 0 is a claim; only origin/main settles it"
    )


def test_the_workflow_still_has_its_job_shape():
    wf = _workflow()
    assert wf["jobs"][JOB]["timeout-minutes"] == 15
    assert wf["permissions"] == {"contents": "write"}
    assert wf["concurrency"]["cancel-in-progress"] is False
