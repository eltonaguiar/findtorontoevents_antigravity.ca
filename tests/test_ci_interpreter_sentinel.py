"""Guards for the pre-merge CPython 3.11 interpreter sentinel (#2619).

The hole: `ci-tests.yml` runs Python 3.12 only on pull_request but 3.11 + 3.12 on
push/schedule. #2610 shipped `sd <= 0.0` and main's 3.11 shard stayed red for 80
minutes, because CPython 3.12's Neumaier compensated `sum()` makes the sd of an
identical-close sample exactly 0.0 while 3.11 leaves a ~3.5e-18 residual. Every PR
check in this repo was 3.12-only, so no PR had to pass it.

The fix these tests police: an `interpreter-sentinel` job that runs a short,
explicitly justified list of float-sensitive test files under 3.11 on every
pull_request. These tests fail on the workflow that shipped the defect.
"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
CI_TESTS = REPO / ".github" / "workflows" / "ci-tests.yml"
MANIFEST = REPO / "ci" / "interpreter_sensitive_tests.txt"


def _workflow_text() -> str:
    return CI_TESTS.read_text(encoding="utf-8")


def _manifest_entries() -> list[str]:
    """Non-comment, non-blank manifest lines, in file order."""
    out = []
    for raw in MANIFEST.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if line and not line.startswith("#"):
            out.append(line)
    return out


def _job_block(job_id: str) -> str:
    """The text of one top-level job in ci-tests.yml, or '' when absent.

    Jobs are indented two spaces under `jobs:`; the block ends at the next
    line that is indented two spaces with a trailing colon, or at EOF.
    """
    text = _workflow_text()
    m = re.search(rf"^  {re.escape(job_id)}:\s*$", text, re.MULTILINE)
    if not m:
        return ""
    start = m.start()
    rest = text[m.end() :]
    nxt = re.search(r"^  [A-Za-z0-9_-]+:\s*$", rest, re.MULTILINE)
    return text[start : m.end() + (nxt.start() if nxt else len(rest))]


# --------------------------------------------------------------------------
# The job exists and is wired to pull_request
# --------------------------------------------------------------------------


def test_a_311_sentinel_job_exists():
    """Before #2619's fix there was no 3.11 leg on a PR at all."""
    block = _job_block("interpreter-sentinel")
    assert block, "no interpreter-sentinel job in ci-tests.yml - PR CI is 3.12-only again"
    assert "3.11" in block, "the sentinel job does not pin Python 3.11"


def test_sentinel_runs_on_every_pull_request():
    """An `if:` that skips PRs, or a paths filter narrowed to nothing, defeats it."""
    block = _job_block("interpreter-sentinel")
    assert block
    assert "pull_request" in block or "always()" in block, (
        "the sentinel must run on pull_request; a job-level `if:` that excludes PRs "
        "would restore the #2619 hole while looking wired"
    )
    lowered = block.lower()
    for bad in ("continue-on-error: true", "|| true"):
        assert bad not in lowered, f"the sentinel must be able to fail the PR (found {bad!r})"


def test_sentinel_runs_the_manifest_not_the_whole_suite():
    """The point is a cheap tripwire; a full 3.11 re-run doubles PR cost (option (a))."""
    block = _job_block("interpreter-sentinel")
    assert block
    assert "ci/interpreter_sensitive_tests.txt" in block, (
        "the sentinel must read ci/interpreter_sensitive_tests.txt so the coverage list is reviewable in one place"
    )


# --------------------------------------------------------------------------
# The manifest is honest
# --------------------------------------------------------------------------


def test_manifest_entries_all_exist():
    entries = _manifest_entries()
    assert entries, "ci/interpreter_sensitive_tests.txt lists no test files"
    missing = [e for e in entries if not (REPO / e).is_file()]
    assert not missing, f"manifest names test files that do not exist: {missing}"


def test_manifest_entries_look_like_test_files():
    bad = [e for e in _manifest_entries() if not re.fullmatch(r"tests/test_[A-Za-z0-9_]+\.py", e)]
    assert not bad, f"manifest entries must be tests/test_*.py paths: {bad}"


def test_the_2612_regression_file_is_covered():
    """The file that shipped `sd <= 0.0` must stay in the list, or the tripwire is moot."""
    assert "tests/test_auto_shutdown_monitor_drawdown.py" in _manifest_entries()


def test_manifest_is_small_enough_to_stay_cheap():
    """A list that grows into 'the whole suite' silently becomes option (a)."""
    assert len(_manifest_entries()) <= 12, (
        "the sentinel manifest has grown past 12 files - either it is honest and small, "
        "or this should become a full 3.11 PR leg (issue #2619 option (a)) with its cost "
        "decided deliberately"
    )


# --------------------------------------------------------------------------
# The runner idiom itself: fail closed on an empty or stale list
# --------------------------------------------------------------------------

_SELECT_STEP = "Select the interpreter-sensitive files"


def _select_step_body() -> str:
    """The `run:` body of the sentinel's select step, read from ci-tests.yml.

    #2636: these tests used to execute a hand-copied `_SELECT_IDIOM`, and the copy
    had already drifted from the program CI runs - no manifest-presence check,
    `sentinel files: N` instead of the deployed `interpreter sentinel: N file(s)`,
    and no `/tmp/sentinel_files` handoff. A copy means an edit to the workflow
    (say, dropping the trailing-space strip) keeps the suite green while changing
    which files the 3.11 leg selects. There is now exactly one writer: the YAML.
    """
    block = _job_block("interpreter-sentinel")
    assert block, "no interpreter-sentinel job in ci-tests.yml"
    lines = block.splitlines()
    step_at = [n for n, line in enumerate(lines) if line.strip().lstrip("- ").strip() == f"name: {_SELECT_STEP}"]
    assert step_at, f"the sentinel has no step named {_SELECT_STEP!r}"
    run_at = next(
        (n for n in range(step_at[0] + 1, len(lines)) if lines[n].strip().startswith("run:")),
        None,
    )
    assert run_at is not None, f"step {_SELECT_STEP!r} has no run: body"
    header = lines[run_at].strip()
    assert re.fullmatch(r"run:\s*\|[+-]?", header), (
        f"step {_SELECT_STEP!r} no longer uses a `run: |` block scalar ({header!r}); "
        "update this extractor rather than falling back to a copy"
    )
    indent = len(lines[run_at]) - len(lines[run_at].lstrip())
    body: list[str] = []
    for line in lines[run_at + 1 :]:
        if line.strip() and (len(line) - len(line.lstrip())) <= indent:
            break
        body.append(line[indent + 2 :].rstrip() if len(line) > indent + 2 else "")
    text = "\n".join(body).rstrip()
    assert "mapfile" in text and "MANIFEST" in text, (
        "the extracted step body does not look like the selector; refusing to test an empty body"
    )
    return text + "\n"


def _bash_step(body: str, cwd: Path) -> subprocess.CompletedProcess:
    """Run a step body the way Actions does: `bash -e` over the script, in workdir.

    The body goes on stdin, not argv: MSYS (Git-bash on Windows) hands a native
    caller's argv through its path converter, so `bash -e -c <body>` receives an
    empty script from Python here and an assignment such as MANIFEST="ci/..."
    reads back empty - a dev-host artifact the Linux runner never sees.
    """
    cmd = ["bash", "-e", "-s"]
    done = subprocess.run(cmd, input=body.encode("utf-8"), cwd=cwd, capture_output=True)
    return subprocess.CompletedProcess(
        cmd, done.returncode, done.stdout.decode("utf-8", "replace"), done.stderr.decode("utf-8", "replace")
    )


def _run_idiom(
    tmp_path: Path, manifest_body: str, files: list[str], body: str | None = None
) -> subprocess.CompletedProcess:
    if body is None:
        (tmp_path / "ci").mkdir()
        (tmp_path / "ci" / "interpreter_sensitive_tests.txt").write_text(manifest_body, encoding="utf-8")
    for rel in files:
        p = tmp_path / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("def test_ok():\n    assert True\n", encoding="utf-8")
    return _bash_step(_select_step_body() if body is None else body, tmp_path)


def test_empty_manifest_fails_the_job(tmp_path):
    """A grep that matches nothing must not hand pytest zero args and report green."""
    res = _run_idiom(tmp_path, "# only comments\n\n", [])
    assert res.returncode == 1, res.stdout + res.stderr
    assert "selects no test files" in res.stdout


def test_manifest_naming_a_missing_file_fails_the_job(tmp_path):
    res = _run_idiom(
        tmp_path,
        "tests/test_present.py\ntests/test_absent.py\n",
        ["tests/test_present.py"],
    )
    assert res.returncode == 1, res.stdout + res.stderr
    assert "manifest names a missing file: tests/test_absent.py" in res.stdout


def test_a_valid_manifest_selects_every_non_comment_line(tmp_path):
    res = _run_idiom(
        tmp_path,
        "# header\ntests/test_a.py\n\ntests/test_b.py  \n",
        ["tests/test_a.py", "tests/test_b.py"],
    )
    assert res.returncode == 0, res.stdout + res.stderr
    assert "interpreter sentinel: 2 file(s)" in res.stdout


def test_the_committed_manifest_passes_the_same_idiom():
    """The deployed step must accept the real manifest verbatim, not just fixtures."""
    files = _manifest_entries()
    proc = _bash_step(_select_step_body(), REPO)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert f"interpreter sentinel: {len(files)} file(s)" in proc.stdout
    handoff = subprocess.run(["bash", "-c", "cat /tmp/sentinel_files"], capture_output=True)
    selected = [x for x in handoff.stdout.decode("utf-8").split("\0") if x]
    assert selected == files, f"the step's /tmp/sentinel_files handoff does not match the manifest: {selected}"


def test_the_missing_manifest_guard_is_covered(tmp_path):
    """Divergence #1 in #2636: the `-f "$MANIFEST"` guard was never executed by a test."""
    res = _bash_step(_select_step_body(), tmp_path)
    assert res.returncode == 1, res.stdout + res.stderr
    assert "is missing, so the 3.11 tripwire cannot run" in res.stdout


def test_the_suite_executes_the_deployed_step_not_a_private_copy(tmp_path):
    """Negative control: mutate the deployed body and the tests must notice.

    Removing the trailing-space strip is exactly the edit #2636 says could ship
    green: with it, "tests/test_b.py  " is a path; without it, it resolves as a
    different (missing) file. If this test passes with the mutated body too, the
    suite is not reading what CI runs.
    """
    body = _select_step_body()
    strip = "| sed -e 's/[[:space:]]*$//')"
    assert strip in body, "the trailing-space strip moved; update this mutation"
    mutated = body.replace(strip, ")")
    assert mutated != body
    files = ["tests/test_a.py", "tests/test_b.py"]
    ok = _run_idiom(tmp_path, "tests/test_a.py\ntests/test_b.py  \n", files)
    assert ok.returncode == 0, ok.stdout + ok.stderr
    bad = _run_idiom(tmp_path, "tests/test_a.py\ntests/test_b.py  \n", files, body=mutated)
    assert bad.returncode == 1, "a body without the trailing-space strip still passed"


def test_no_second_copy_of_the_selector_is_kept_in_this_file():
    """The #2636 defect was a private copy in this module; keep it gone."""
    assert "_SELECT_IDIOM" not in globals(), "the private copy is back; read the YAML instead"


# --------------------------------------------------------------------------
# The gap this closes must not silently reopen
# --------------------------------------------------------------------------


def test_pr_matrix_is_still_narrow_so_the_sentinel_is_what_covers_311():
    """Documents the tradeoff: PR legs stay 3.12-only, so 3.11 coverage = the sentinel.

    If someone later widens the PR matrix to both interpreters, this test should be
    updated together with removing the sentinel - not left to drift.
    """
    text = _workflow_text()
    assert "github.event_name == 'pull_request'" in text, (
        "the PR python-version branch changed shape; re-check that PR CI still runs "
        "3.11 somewhere (sentinel or full leg) before relaxing this test"
    )
    assert _job_block("interpreter-sentinel"), "PR legs are 3.12-only and the sentinel is gone"
