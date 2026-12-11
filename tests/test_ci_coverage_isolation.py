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


def test_the_upload_step_uses_the_env_var_the_job_writes():
    """The writer and the uploader must not drift apart again.

    COVERAGE_FILE is the job's single source of truth for the file name. The upload
    step used to repeat that name as a literal; when the env var gained the
    interpreter suffix the literal did not, the upload matched nothing, and it
    still reported success because `if-no-files-found` was `warn`. Main went red
    ten minutes later in the ratchet instead (runs 48862804530, 48864154233).
    """
    step = next(s for s in _steps("test") if str(s.get("name", "")).startswith("Upload coverage data"))
    with_ = step.get("with") or {}
    assert str(with_.get("path", "")).strip() == "${{ env.COVERAGE_FILE }}", (
        "the upload must read the env var the job writes, not a copy of its current value: "
        f"got {with_.get('path')!r}"
    )
    assert with_.get("include-hidden-files") is True, ".coverage is a dotfile; hidden files must be included"
    assert with_.get("if-no-files-found") == "error", (
        "an empty coverage upload must fail the shard that produced it, not warn and fail the ratchet later"
    )
