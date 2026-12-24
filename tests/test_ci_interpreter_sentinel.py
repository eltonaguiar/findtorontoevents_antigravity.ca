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
    rest = text[m.end():]
    nxt = re.search(r"^  [A-Za-z0-9_-]+:\s*$", rest, re.MULTILINE)
    return text[start:m.end() + (nxt.start() if nxt else len(rest))]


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

_SELECT_IDIOM = r"""
set -u
MANIFEST="ci/interpreter_sensitive_tests.txt"
mapfile -t FILES < <(sed -e 's/\r$//' "$MANIFEST" \
  | grep -vE '^[[:space:]]*(#|$)' \
  | sed -e 's/[[:space:]]*$//')
if [ "${#FILES[@]}" -eq 0 ]; then
  echo "::error title=interpreter-sentinel::ci/interpreter_sensitive_tests.txt selects no test files; the 3.11 tripwire would pass while testing nothing"
  exit 1
fi
missing=0
for f in "${FILES[@]}"; do
  [ -f "$f" ] || { echo "::error title=interpreter-sentinel::manifest names a missing file: $f"; missing=1; }
done
[ "$missing" -eq 0 ] || exit 1
echo "sentinel files: ${#FILES[@]}"
"""


def _run_idiom(tmp_path: Path, manifest_body: str, files: list[str]) -> subprocess.CompletedProcess:
    (tmp_path / "ci").mkdir()
    (tmp_path / "ci" / "interpreter_sensitive_tests.txt").write_text(manifest_body, encoding="utf-8")
    for rel in files:
        p = tmp_path / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("def test_ok():\n    assert True\n", encoding="utf-8")
    return subprocess.run(
        ["bash", "-e", "-c", _SELECT_IDIOM],
        cwd=tmp_path,
        capture_output=True,
        text=True,
    )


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
    assert "sentinel files: 2" in res.stdout


def test_the_committed_manifest_passes_the_same_idiom():
    """The idiom above must accept the real manifest verbatim, not just fixtures."""
    body = MANIFEST.read_text(encoding="utf-8")
    files = _manifest_entries()
    proc = subprocess.run(
        ["bash", "-e", "-c", _SELECT_IDIOM],
        cwd=REPO,
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    # The `or files` this line used to carry made the assertion unfailable: the
    # right operand only evaluates when the left is false, and by then returncode
    # == 0 already guarantees a non-empty selection. Compare the bash idiom's
    # count against the Python count instead - two readers of the same file that
    # can disagree, which is the only thing this line can honestly test.
    assert f"sentinel files: {len(files)}" in proc.stdout, (
        f"the runner selected a different number of files than the manifest lists "
        f"({len(files)}); manifest head:\n{body[:200]}\n--- runner stdout ---\n{proc.stdout}"
    )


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
