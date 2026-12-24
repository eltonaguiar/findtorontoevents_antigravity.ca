"""Guard: every paths-filtered workflow must be triggerable by an edit to its own file.

Issue #2641. GitHub evaluates `on.push.paths` / `on.pull_request.paths` as
globs where `*` and `?` stop at `/` and `**` does not. A workflow that filters
on paths but whose own file matches none of its patterns can never run when
someone edits it -- which is how a gate silently stops being a gate. #2637 fixed
one instance (ci-tests.yml gained `ci/**`); this test pins the invariant for
every workflow so the next one is caught in review instead of years later.

The detector lives in tools/check_workflow_self_match.py and is the same code
CI would run; this module asserts it passes, and separately proves the detector
can fail (a synthetic tree with one non-self-matching workflow must be counted),
so a green suite here is not a vacuous pass.
"""
from __future__ import annotations

import sys
import textwrap
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "tools"))

from check_workflow_self_match import glob_to_regex, path_matches, scan  # noqa: E402

WORKFLOW_DIR = REPO_ROOT / ".github" / "workflows"

# 96 configs existed when this guard landed (2026-12-24). A floor, not an
# equality: new workflows may add configs, but a broken parser must not be able
# to shrink the set to zero and pass.
MIN_PATHS_FILTERED_CONFIGS = 90


def test_glob_star_does_not_cross_slash():
    assert glob_to_regex(".github/workflows/*.yml").match(".github/workflows/ci-tests.yml")
    assert not glob_to_regex(".github/workflows/*.yml").match(".github/workflows/a/b.yml")
    assert not glob_to_regex("audit_dashboard/*.html").match("audit_dashboard/x/y.html")


def test_glob_doublestar_crosses_slash():
    assert glob_to_regex("**/*.py").match("tools/deep/nested/x.py")
    assert glob_to_regex("tools/**").match("tools/a/b/c.py")
    # `**/` also matches zero directories
    assert glob_to_regex("**/*.py").match("x.py")


def test_negation_removes_a_match():
    pats = ["**/*.py", "!docs/**"]
    assert path_matches("tools/x.py", pats)
    assert not path_matches("docs/x.py", pats)


def _write_workflow(root: Path, name: str, body: str) -> None:
    d = root / ".github" / "workflows"
    d.mkdir(parents=True, exist_ok=True)
    (d / name).write_text(textwrap.dedent(body), encoding="utf-8")


def test_detector_fires_on_a_non_self_matching_workflow(tmp_path):
    """Non-vacuity: the checker must be able to fail."""
    _write_workflow(
        tmp_path,
        "narrow.yml",
        """\
        name: narrow
        on:
          push:
            paths:
              - 'src/**/*.py'
          pull_request:
            paths:
              - 'src/**/*.py'
        jobs: {a: {runs-on: ubuntu-latest, steps: [{run: 'true'}]}}
        """,
    )
    res = scan(tmp_path)
    assert res["paths_filtered_configs"] == 2
    assert res["failing_configs"] == 2, res["failing"]
    assert res["pull_request_gates_failing"] == 1
    assert {c["workflow"] for c in res["failing"]} == {"narrow.yml"}


def test_detector_is_quiet_when_every_workflow_self_matches(tmp_path):
    _write_workflow(
        tmp_path,
        "selfmatching.yml",
        """\
        name: selfmatching
        on:
          push:
            paths:
              - 'src/**/*.py'
              - '.github/workflows/selfmatching.yml'
        jobs: {a: {runs-on: ubuntu-latest, steps: [{run: 'true'}]}}
        """,
    )
    res = scan(tmp_path)
    assert res["paths_filtered_configs"] == 1
    assert res["failing_configs"] == 0, res["failing"]


def test_workflow_without_paths_filter_is_not_counted(tmp_path):
    _write_workflow(
        tmp_path,
        "unfiltered.yml",
        """\
        name: unfiltered
        on: [push, pull_request]
        jobs: {a: {runs-on: ubuntu-latest, steps: [{run: 'true'}]}}
        """,
    )
    res = scan(tmp_path)
    assert res["paths_filtered_configs"] == 0


def test_real_repo_has_paths_filtered_workflows():
    """Guards against a silent parser failure looking like a clean tree."""
    res = scan(REPO_ROOT)
    assert res["unparsable"] == [], res["unparsable"]
    assert res["paths_filtered_configs"] >= MIN_PATHS_FILTERED_CONFIGS, (
        f"only {res['paths_filtered_configs']} paths-filtered configs found; the "
        "parser or the workflow layout changed"
    )


def test_every_paths_filtered_workflow_matches_its_own_file():
    res = scan(REPO_ROOT)
    detail = "\n".join(
        f"  {c['workflow']} [{c['trigger']}]: none of {c['patterns']} matches "
        f"{c['path']}" for c in res["failing"]
    )
    assert res["failing_configs"] == 0, (
        f"{res['failing_configs']} paths-filtered config(s) cannot be triggered by an "
        f"edit to their own workflow file ({res['pull_request_gates_failing']} of them "
        f"pull_request gates). Add '.github/workflows/<file>.yml' to the paths list "
        f"(#2641):\n{detail}"
    )
