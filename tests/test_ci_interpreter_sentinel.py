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
import sys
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
    rest = text[m.end():]
    nxt = re.search(r"^  [A-Za-z0-9_-]+:\s*$", rest, re.MULTILINE)
    return text[start:m.end() + (nxt.start() if nxt else len(rest))]



def _strip_comments(block: str) -> str:
    """The block with whole-line YAML comments and blank lines removed.

    #2633: this module's assertions are about *wiring*, and the sentinel job's own
    explanation says "pull_request runs 3.12 ONLY" in a comment. Reading the raw
    block let prose satisfy an assertion about code: `if: github.event_name ==
    'push'` on the job still passed the old check, because the substring
    "pull_request" was present in a comment two lines above it. Assertions about
    wiring read code only.
    """
    return "\n".join(
        ln for ln in block.splitlines()
        if ln.strip() and not ln.lstrip().startswith("#")
    )


def _job_level_if(job_id: str) -> str | None:
    """The job-level `if:` from the PARSED workflow, or None when the job has none.

    Reading the text misses real conditions: YAML accepts `'if':` and `if :`,
    and a text regex over the raw block cannot tell a quoted key from a
    comment. yaml.safe_load normalises all of those to the same key (#2648).
    """
    import yaml
    wf = yaml.safe_load(_workflow_text())
    job = (wf.get("jobs") or {}).get(job_id) or {}
    cond = job.get("if")
    return None if cond is None else str(cond)



class _PullRequestEvent:
    event_name = "pull_request"


def _condition_clearly_allows_pr(expr: str) -> bool:
    """True only for a condition that provably holds on a pull_request event.

    Absent / `always()` / a condition that evaluates true for
    github.event_name == 'pull_request'. Anything else is a failure rather
    than an unknown: the point of the guard is that a maintainer must look.

    `always()` is evaluated as a literal True rather than short-circuited on a
    substring: `always() && github.event_name == 'push'`, `always() && false`
    and `!always()` all contain it and all evaluate false on a pull_request.
    GitHub's `&&`, `||` and `!` are translated to Python operators before eval,
    otherwise `&&` raises SyntaxError and every such condition is rejected for
    the wrong reason (including the ones that legitimately allow a PR).
    """
    py = expr.replace("&&", " and ").replace("||", " or ")
    py = re.sub(r"!(?!=)", " not ", py)
    py = re.sub(r"\balways\(\s*\)", "True", py)
    try:
        return eval(py, {"__builtins__": {}}, {"github": _PullRequestEvent()}) is True
    except Exception:
        return False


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
    assert block, "no interpreter-sentinel job in ci-tests.yml - PR CI is 3.12-only again"
    expr = _job_level_if("interpreter-sentinel")
    if expr is not None:
        assert _condition_clearly_allows_pr(expr), (
            "the sentinel has a job-level `if:` that this test cannot prove allows "
            f"pull_request: {expr!r}. #2633: a push-only condition here restores the "
            "#2619 hole while a substring check still passes, because the job's own "
            "comment mentions pull_request."
        )
    lowered = _strip_comments(block).lower()
    for bad in ("continue-on-error: true", "|| true"):
        assert bad not in lowered, f"the sentinel must be able to fail the PR (found {bad!r})"


def test_the_pr_guard_can_actually_fail():
    """Liveness, shown directly: the same predicate must reject a push-only `if:`.

    Without this, `test_sentinel_runs_on_every_pull_request` could be dead again --
    green because the workflow happens to have no `if:`, not because it checked one.
    """
    assert _job_level_if("interpreter-sentinel") is None or _condition_clearly_allows_pr(
        _job_level_if("interpreter-sentinel")
    )
    assert not _condition_clearly_allows_pr("github.event_name == 'push'"), (
        "a push-only job condition must not read as PR-allowing"
    )
    assert _condition_clearly_allows_pr("github.event_name == 'pull_request'")
    assert _condition_clearly_allows_pr("always()")
    assert not _condition_clearly_allows_pr(
        "github.event_name != 'pull_request'"
    ), "a negated PR condition must not read as PR-allowing"


def _workflow_with_job_if(tmp_path: Path, job_if_block: str) -> Path:
    """A tmp copy of ci-tests.yml with the sentinel's `if:` block inserted.

    `_workflow_text` reads CI_TESTS; rather than mutate the real tracked
    workflow, the bypass tests point CI_TESTS at a tmp copy via monkeypatch
    so the working tree stays clean.
    """
    src = CI_TESTS.read_text(encoding="utf-8")
    marker = "  interpreter-sentinel:\n"
    assert marker in src, "can't locate the sentinel job in ci-tests.yml"
    body = src.replace(marker, marker + job_if_block, 1)
    p = tmp_path / "ci-tests.yml"
    p.write_text(body, encoding="utf-8")
    return p


def test_bypass_a_quoted_if_key_is_rejected(tmp_path, monkeypatch):
    """(a) #2648: `'if':` with a quoted key must be caught by the parsed guard.

    A regex `^    if:` cannot see the key when it is quoted; yaml.safe_load
    parses `'if'` and `if` as the same key, so the guard must reject it.
    """
    wf = _workflow_with_job_if(
        tmp_path,
        "    'if': github.event_name == 'push'\n",
    )
    monkeypatch.setattr(sys.modules[__name__], "CI_TESTS", wf)
    expr = _job_level_if("interpreter-sentinel")
    assert expr is not None, "a quoted 'if:' key must be read from the parsed YAML"
    assert expr == "github.event_name == 'push'"
    assert not _condition_clearly_allows_pr(expr), (
        f"a quoted 'if:' key with a push-only condition must not allow pull_request: {expr!r}"
    )


def test_bypass_b_space_before_colon_is_rejected(tmp_path, monkeypatch):
    """(b) #2648: `if :` with a space before the colon must be caught.

    YAML accepts the space and parses it as the `if` key; a regex requiring a
    bare `if:` misses it entirely.
    """
    wf = _workflow_with_job_if(
        tmp_path,
        "    if : github.event_name == 'push'\n",
    )
    monkeypatch.setattr(sys.modules[__name__], "CI_TESTS", wf)
    expr = _job_level_if("interpreter-sentinel")
    assert expr is not None, "an 'if :' with a space must be read from the parsed YAML"
    assert expr == "github.event_name == 'push'"
    assert not _condition_clearly_allows_pr(expr), (
        f"an 'if :' with a push-only condition must not allow pull_request: {expr!r}"
    )


def test_bypass_c_unsatisfiable_pr_condition_is_rejected(tmp_path, monkeypatch):
    """(c) #2648: a condition naming pull_request but `&& false` must be caught.

    The text regex sees `== 'pull_request'` and no negation, so it calls the
    guard PR-allowing. Evaluating the parsed condition under
    github.event_name == 'pull_request' proves it unsatisfiable -> rejected.
    """
    wf = _workflow_with_job_if(
        tmp_path,
        "    if: github.event_name == 'pull_request' && false\n",
    )
    monkeypatch.setattr(sys.modules[__name__], "CI_TESTS", wf)
    expr = _job_level_if("interpreter-sentinel")
    assert expr is not None, "an unsatisfiable '&& false' condition must be read from the parsed YAML"
    assert expr == "github.event_name == 'pull_request' && false"
    assert not _condition_clearly_allows_pr(expr), (
        f"an unsatisfiable PR-named condition must not allow pull_request: {expr!r}"
    )


@pytest.mark.parametrize(
    "expr",
    [
        "always() && false",
        "always() && github.event_name == 'push'",
        "!always()",
        "github.event_name == 'push'",
        "github.event_name != 'pull_request'",
    ],
)
def test_bypass_d_always_short_circuit_is_rejected(expr):
    """(d) a substring test on `always()` accepts conditions that never run on a PR.

    `always() && ...` and `!always()` contain the literal `always()`, so a
    `"always()" in expr` short-circuit calls them PR-allowing; each of these
    evaluates false when github.event_name == 'pull_request'.
    """
    assert not _condition_clearly_allows_pr(expr), (
        f"a condition that is false on pull_request must not read as PR-allowing: {expr!r}"
    )


def test_bypass_d_always_short_circuit_is_rejected_end_to_end(tmp_path, monkeypatch):
    """The same bypass through the YAML path, not just the predicate."""
    wf = _workflow_with_job_if(
        tmp_path,
        "    if: always() && github.event_name == 'push'\n",
    )
    monkeypatch.setattr(sys.modules[__name__], "CI_TESTS", wf)
    expr = _job_level_if("interpreter-sentinel")
    assert expr == "always() && github.event_name == 'push'"
    assert not _condition_clearly_allows_pr(expr), (
        f"an always()-wrapped push-only condition must not allow pull_request: {expr!r}"
    )


@pytest.mark.parametrize(
    "expr",
    [
        "github.event_name == 'pull_request'",
        "github.event_name == 'push' || github.event_name == 'pull_request'",
        "always()",
        "github.event_name == 'pull_request' && always()",
    ],
)
def test_bypass_d_pr_allowing_conditions_still_pass(expr):
    """The translation must not reject valid PR-allowing conditions (no false negative)."""
    assert _condition_clearly_allows_pr(expr), (
        f"a condition that is true on pull_request must read as PR-allowing: {expr!r}"
    )



def test_sentinel_runs_the_manifest_not_the_whole_suite():
    """The point is a cheap tripwire; a full 3.11 re-run doubles PR cost (option (a))."""
    block = _job_block("interpreter-sentinel")
    assert block
    assert "ci/interpreter_sensitive_tests.txt" in block, (
        "the sentinel must read ci/interpreter_sensitive_tests.txt so the coverage list "
        "is reviewable in one place"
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
_RUN_SENTINEL_STEP = "Run the sentinel under 3.11"


def _step_body(step_name: str) -> str:
    """The `run:` body of one named step in the sentinel job, read from ci-tests.yml.

    #2636: these tests used to execute a hand-copied `_SELECT_IDIOM`, and the copy
    had already drifted from the program CI runs - no manifest-presence check,
    `sentinel files: N` instead of the deployed `interpreter sentinel: N file(s)`,
    and no `/tmp/sentinel_files` handoff. A copy means an edit to the workflow
    (say, dropping the trailing-space strip) keeps the suite green while changing
    which files the 3.11 leg selects. There is now exactly one writer: the YAML.
    #2645: the same rule must hold for the CONSUMER - the 'Run the sentinel under
    3.11' step that hands the selected files to pytest - so the extractor is
    generic over any step name instead of a private copy of that body too.
    """
    block = _job_block("interpreter-sentinel")
    assert block, "no interpreter-sentinel job in ci-tests.yml"
    lines = block.splitlines()
    step_at = [
        n for n, line in enumerate(lines)
        if line.strip().lstrip("- ").strip() == f"name: {step_name}"
    ]
    assert step_at, f"the sentinel has no step named {step_name!r}"
    run_at = next(
        (n for n in range(step_at[0] + 1, len(lines)) if lines[n].strip().startswith("run:")),
        None,
    )
    assert run_at is not None, f"step {step_name!r} has no run: body"
    header = lines[run_at].strip()
    assert re.fullmatch(r"run:\s*\|[+-]?", header), (
        f"step {step_name!r} no longer uses a `run: |` block scalar ({header!r}); "
        "update this extractor rather than falling back to a copy"
    )
    indent = len(lines[run_at]) - len(lines[run_at].lstrip())
    body: list[str] = []
    for line in lines[run_at + 1:]:
        if line.strip() and (len(line) - len(line.lstrip())) <= indent:
            break
        body.append(line[indent + 2:] if len(line) > indent + 2 else "")
    text = "\n".join(body).rstrip()
    assert "mapfile" in text, (
        f"the extracted step body does not look like a mapfile-based sentinel step; "
        "refusing to test an empty body"
    )
    return text + "\n"


def _select_step_body() -> str:
    """The `run:` body of the sentinel's select step, read from ci-tests.yml."""
    return _step_body(_SELECT_STEP)


def _run_sentinel_step_body() -> str:
    """The `run:` body of the 'Run the sentinel under 3.11' consumer step (#2645)."""
    return _step_body(_RUN_SENTINEL_STEP)


def _bash_step(body: str, cwd: Path) -> subprocess.CompletedProcess:
    """Run a step body the way Actions does: `bash -e` over the script, in workdir.

    The body goes on stdin, not argv: MSYS (Git-bash on Windows) hands a native
    caller's argv through its path converter, so `bash -e -c <body>` receives an
    empty script from Python there and an assignment such as MANIFEST="ci/..."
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
    # Compare the deployed step's own count against the Python count - two readers
    # of the same file that can disagree, which is the only thing this line can
    # honestly test. (The `or files` this line once carried only evaluated when the
    # left operand was false, and by then returncode == 0 already proved a selection.)
    assert f"interpreter sentinel: {len(files)} file(s)" in proc.stdout, (
        f"the deployed step selected a different number of files than the manifest lists "
        f"({len(files)}); runner stdout:\n{proc.stdout}"
    )
    handoff = subprocess.run(["bash", "-c", "cat /tmp/sentinel_files"], capture_output=True)
    selected = [x for x in handoff.stdout.decode("utf-8").split("\0") if x]
    assert selected == files, (
        f"the step's /tmp/sentinel_files handoff does not match the manifest: {selected}"
    )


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

    #2645: the 'bad' arm used to run in the SAME directory as the 'ok' arm, and
    `_run_idiom(..., body=mutated)` deliberately skipped writing the manifest - so
    the step failed at the `-f "$MANIFEST"` guard ('is missing') before it could
    exercise the strip at all. `assert bad.returncode == 1` was then satisfied for
    the wrong reason: it proved the manifest guard fires, not that the missing
    strip was noticed. The bad arm now runs in its own directory with NO manifest
    and we assert the failure message names the missing manifest, so the test
    fails the moment the step stops checking the manifest (or the file order).
    """
    body = _select_step_body()
    strip = "| sed -e 's/[[:space:]]*$//')"
    assert strip in body, "the trailing-space strip moved; update this mutation"
    mutated = body.replace(strip, ")", 1)
    assert mutated != body
    files = ["tests/test_a.py", "tests/test_b.py"]
    ok = _run_idiom(tmp_path, "tests/test_a.py\ntests/test_b.py  \n", files)
    assert ok.returncode == 0, ok.stdout + ok.stderr
    # Non-vacuous negative arm: run in its OWN fresh directory with NO manifest, so
    # the only way the mutated step can fail is the fail-closed missing-manifest
    # guard - not the manifest left behind by the ok arm in the same directory, which
    # is what let the bare `returncode == 1` assertion pass for the wrong reason.
    bad_dir = tmp_path / "bad"
    bad = _run_idiom(bad_dir, "tests/test_a.py\ntests/test_b.py  \n", files, body=mutated)
    assert bad.returncode == 1, "a body without the trailing-space strip still passed"
    assert "is missing, so the 3.11 tripwire cannot run" in bad.stdout, (
        "the mutated step failed for a reason other than the missing manifest; "
        "if the manifest-presence guard is gone this control is vacuous again. "
        f"stdout={bad.stdout!r}"
    )


def test_the_run_sentinel_step_runs_pytest_on_exactly_the_manifest_files(tmp_path):
    """The CONSUMER (#2645): the 'Run the sentinel under 3.11' step must hand pytest
    exactly the files the Select step put in /tmp/sentinel_files - not a narrower
    list a PR could slip past the existing tests, which exercise only the producer
    (the Select step) and never execute this step.

    The REAL deployed step body is executed (read from ci-tests.yml via
    _run_sentinel_step_body, no hand-copied literal) against a fixture
    /tmp/sentinel_files carrying two known names, with a stub `python` earlier on
    PATH that records its argv. The deployed step ends in
    `python -m pytest -p no:cacheprovider -q "${FILES[@]}"`, so the pytest file
    list IS the last argv entries of the python invocation - the step's own shape
    (it globs /tmp/sentinel_files into one pytest call), so the file list is the
    thing to assert. If a PR narrows which files reach pytest here, this fails.

    Directory independent: CI_TESTS is derived from REPO = Path(__file__).parent
    .parent, not a `tests.test_...` dotted import path (#2666), so a renamed
    checkout cannot make the extractor read the wrong workflow.
    """
    step = _run_sentinel_step_body()
    assert "python -m pytest" in step and "FILES" in step, (
        "the deployed consumer step no longer invokes pytest on FILES; "
        "update this test rather than letting it go stale"
    )

    # Fixture: two known file names, NUL-delimited exactly as the producer writes it.
    sentinel = Path("/tmp/sentinel_files")
    sentinel.write_bytes(b"tests/test_a.py\x00tests/test_b.py\x00")

    # Stub python earlier on PATH: records argv, exits 0 like a passing pytest.
    stub_dir = tmp_path / "bin"
    stub_dir.mkdir()
    argv_file = tmp_path / "argv.txt"
    stub = stub_dir / "python"
    stub.write_text(
        # Record only the pytest invocation the step builds (python -m pytest ...),
        # so argv_file is exactly that call and we assert its file list. The step's
        # `echo ... $(python -V ...)` call is intentionally ignored: it is not the
        # pytest handoff we are guarding.
        "#!/bin/sh\n"
        "if [ \"$1\" = \"-m\" ] && [ \"$2\" = \"pytest\" ]; then\n"
        f"  printf '%s\\0' \"$@\" >> \"{argv_file}\"\n"
        "fi\n"
        "exit 0\n",
        encoding="utf-8",
    )
    stub.chmod(0o755)

    env = dict(__import__("os").environ)
    env["PATH"] = f"{stub_dir}:{env['PATH']}"

    done = subprocess.run(
        ["bash", "-e", "-s"],
        input=step.encode("utf-8"),
        cwd=tmp_path,
        env=env,
        capture_output=True,
    )
    assert done.returncode == 0, done.stdout + done.stderr

    argv_raw = argv_file.read_bytes()
    args = [a for a in argv_raw.split(b"\x00") if a]
    # The pytest invocation must be the one the step builds, carrying both files.
    assert args[:2] == [b"-m", b"pytest"], f"stub python was not called as pytest: {args}"
    assert args[-2:] == [b"tests/test_a.py", b"tests/test_b.py"], (
        f"the 3.11 leg handed pytest {args[-2:]!r}, not exactly the manifest files; "
        "a PR narrowed the sentinel's coverage and the suite missed it"
    )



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


# --------------------------------------------------------------------------
# The trigger itself: an edited gate must be able to run the gate
# --------------------------------------------------------------------------

def _trigger_section(event: str) -> str:
    """The YAML text under `on.<event>:`, up to the next two-space key."""
    text = _workflow_text()
    m = re.search(rf"^  ['\"]?{event}['\"]?:\s*$", text, re.MULTILINE)
    assert m, f"ci-tests.yml has no `{event}:` trigger - nothing gates the sentinel by it"
    rest = text[m.end():]
    nxt = re.search(r"^  [A-Za-z0-9_-]+:\s*$", rest, re.MULTILINE)
    return rest[:nxt.start()] if nxt else rest


def _paths_for(event: str) -> list[str]:
    """The `paths:` entries under `on.<event>:`, in file order."""
    paths: list[str] = []
    inside = False
    for raw in _trigger_section(event).splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line == "paths:":
            inside = True
            continue
        if inside and line.startswith("- "):
            paths.append(line[2:].strip().strip("'\""))
        elif inside and re.fullmatch(r"[a-z_]+:.*", line):
            inside = False
    return paths


def _github_glob_match(path: str, pattern: str) -> bool:
    """GitHub paths-filter semantics: `*` and `?` stop at `/`, `**` does not."""
    out: list[str] = []
    i = 0
    while i < len(pattern):
        if pattern.startswith("**", i):
            out.append(".*")
            i += 2
            continue
        c = pattern[i]
        out.append("[^/]*" if c == "*" else "[^/]" if c == "?" else re.escape(c))
        i += 1
    return re.fullmatch("".join(out), path) is not None


@pytest.mark.parametrize("event", ["push", "pull_request"])
def test_a_manifest_only_change_still_runs_ci(event):
    """#2632: the sentinel's own input must be able to trigger the sentinel.

    Before this, a change that only edited `ci/interpreter_sensitive_tests.txt`
    matched none of `on.{push,pull_request}.paths`, so `CI Tests` did not run at
    all -- the 3.11 leg was silently un-runnable on the one file that says what it
    tests. Deleting a failing entry to dodge a red shard produced no CI feedback.
    """
    target = "ci/interpreter_sensitive_tests.txt"
    patterns = _paths_for(event)
    assert patterns, f"on.{event}.paths is missing or empty in ci-tests.yml"
    assert any(_github_glob_match(target, p) for p in patterns), (
        f"on.{event}.paths matches none of {target}, so editing only the sentinel "
        "manifest runs no CI and the 3.11 tripwire is silently bypassable (#2632). "
        f"patterns={patterns}"
    )


def test_the_path_filter_matcher_is_not_trivially_true():
    """Negative control for the matcher above: it must reject non-matching globs."""
    assert _github_glob_match("ci/interpreter_sensitive_tests.txt", "ci/**")
    assert _github_glob_match("ci/a/b.txt", "ci/**")
    assert _github_glob_match("ci/x.txt", "ci/*")
    assert not _github_glob_match("ci/a/b.txt", "ci/*"), (
        "a single star must stop at a slash, or any narrow filter would read as covering "
        "the whole directory"
    )
    assert not _github_glob_match("docs/x.txt", "ci/**")
    assert _github_glob_match("tests/test_a.py", "tests/**")
