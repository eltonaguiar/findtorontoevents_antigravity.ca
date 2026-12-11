"""Regression guard: coverage data from different interpreters must not collide.

What happened (main run 48847948127, issue #2182). The matrix runs 3 shards on each
of two interpreters. Every leg wrote its coverage to `.coverage.<shard>`, so the
3.11 and 3.12 files carried the SAME name inside different artifacts. The ratchet
downloaded them with `merge-multiple: true` into one directory, one file clobbered
the other, and `coverage combine` died on the result:

    sqlite3.DatabaseError: database disk image is malformed

It failed closed (the ratchet refuses to report a number it cannot measure), which
is the right behaviour, but on main only — pull requests run one interpreter, so
the bug could not appear on a PR at all. That asymmetry is why this test reads the
workflow instead of relying on the PR run.

Two properties are pinned: the written file name distinguishes the interpreter, and
the ratchet combines a single interpreter's data.
"""
from __future__ import annotations

from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
WORKFLOW = REPO_ROOT / ".github" / "workflows" / "ci-tests.yml"


def _doc() -> dict:
    return yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))


def _steps(job: str) -> list[dict]:
    return _doc()["jobs"][job]["steps"]


def test_coverage_filename_distinguishes_the_interpreter():
    env = _doc()["jobs"]["test"].get("env") or {}
    coverage_file = str(env.get("COVERAGE_FILE", ""))
    assert "${{ matrix.shard }}" in coverage_file, (
        "coverage must stay per shard, or the shards overwrite each other"
    )
    assert "${{ matrix.python-version }}" in coverage_file, (
        "the interpreter must be in the file name: 3.11 and 3.12 legs otherwise write "
        "the same path and `coverage combine` reads a clobbered sqlite database"
    )


def test_the_ratchet_combines_one_interpreters_data():
    step = next(s for s in _steps("coverage-ratchet") if s.get("name", "").startswith("Download"))
    pattern = str((step.get("with") or {}).get("pattern", ""))
    assert pattern, "the download step must name an artifact pattern"
    assert "py3.12" in pattern, (
        f"the ratchet must combine a single interpreter's coverage, got pattern {pattern!r}; "
        "mixing 3.11 and 3.12 databases is what produced 'database disk image is malformed'"
    )
    assert pattern.endswith("*"), "the pattern must still match every shard of that interpreter"
    assert "shard" not in pattern, (
        "scoping the download to one shard would make the ratchet measure part of the suite "
        "while reporting it as the whole"
    )


def test_the_matrix_still_runs_both_interpreters_on_main():
    """The collision only exists because main runs two interpreters; keep that explicit."""
    matrix = _doc()["jobs"]["test"]["strategy"]["matrix"]
    assert "python-version" in matrix
    expression = str(matrix["python-version"])
    assert "3.11" in expression and "3.12" in expression


def test_the_upload_reads_the_same_variable_it_writes():
    """The path must come from env, not a hand-copied name.

    When COVERAGE_FILE gained the interpreter suffix, the upload step still said
    `.coverage.<shard>`, matched nothing, and reported success while uploading zero
    files (run 48862804530: "Found 4 artifact(s) ... Total of 0 downloaded"). The
    ratchet then refused to measure, 10 minutes later, as an unrelated-looking red.
    """
    step = next(s for s in _steps("test") if s.get("name", "").startswith("Upload coverage"))
    path = str((step.get("with") or {}).get("path", ""))
    assert path.strip() == "${{ env.COVERAGE_FILE }}", (
        f"the upload path must be ${{{{ env.COVERAGE_FILE }}}}, got {path!r}"
    )


def test_an_empty_coverage_upload_fails_here_not_at_the_ratchet():
    step = next(s for s in _steps("test") if s.get("name", "").startswith("Upload coverage"))
    with_ = step.get("with") or {}
    assert with_.get("include-hidden-files") is True, "a .coverage dotfile needs this"
    assert with_.get("if-no-files-found") == "error", (
        "`warn` lets an empty upload pass and pushes the failure to the ratchet job, "
        "where it no longer looks like a coverage-upload problem"
    )
