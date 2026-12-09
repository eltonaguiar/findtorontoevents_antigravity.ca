"""Acceptance tests for `tools/check_workflow_pythonpath.py`.

The guard exists because a `python path/to/script.py` step puts the *script's
directory* on ``sys.path[0]``; repo-root packages are invisible, so the step
prints "No module named '<pkg>'" and quietly skips its work while the job stays
green.  These tests pin both directions:

* the real repository must be clean (no such step today);
* a stripped ``PYTHONPATH`` must make the guard fail (it really detects the bug).
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
TOOL = REPO / "tools" / "check_workflow_pythonpath.py"

sys.path.insert(0, str(REPO / "tools"))
import check_workflow_pythonpath as guard  # noqa: E402


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------
def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(textwrap.dedent(text).lstrip("\n"), encoding="utf-8", newline="\n")


def _workflow(script: str, *, pythonpath: bool, job_level: bool = False, python: str = "python") -> str:
    lines = ["name: fixture", "on: [workflow_dispatch]", "jobs:", "  job:"]
    if pythonpath and job_level:
        lines += ["    env:", "      PYTHONPATH: ${{ github.workspace }}"]
    lines += ["    runs-on: ubuntu-latest", "    steps:", "      - name: run"]
    if pythonpath and not job_level:
        lines += ["        env:", "          PYTHONPATH: ${{ github.workspace }}"]
    lines.append("        run: %s %s" % (python, script))
    return "\n".join(lines) + "\n"


def _mini_repo(tmp_path: Path) -> Path:
    """A repo whose only top-level package is `tools`, plus a script in it."""
    _write(tmp_path / "tools" / "__init__.py", "")
    _write(tmp_path / "tools" / "worker.py", "from tools.helper import VALUE\nprint(VALUE)\n")
    _write(tmp_path / "tools" / "helper.py", "VALUE = 1\n")
    return tmp_path


def _scan(repo: Path) -> dict:
    return guard.scan(str(repo))


# ---------------------------------------------------------------------------
# the rule
# ---------------------------------------------------------------------------
def test_flags_step_without_pythonpath(tmp_path):
    repo = _mini_repo(tmp_path)
    _write(repo / ".github" / "workflows" / "bad.yml", _workflow("tools/worker.py", pythonpath=False))
    result = _scan(repo)
    assert len(result["violations"]) == 1, result
    v = result["violations"][0]
    assert v["script"] == "tools/worker.py"
    assert v["missing_root_packages"] == ["tools"]
    assert v["workflow"] == "bad.yml"


def test_step_level_pythonpath_is_enough(tmp_path):
    repo = _mini_repo(tmp_path)
    _write(repo / ".github" / "workflows" / "good.yml", _workflow("tools/worker.py", pythonpath=True))
    assert _scan(repo)["violations"] == []


def test_job_level_pythonpath_is_enough(tmp_path):
    repo = _mini_repo(tmp_path)
    _write(repo / ".github" / "workflows" / "good.yml",
           _workflow("tools/worker.py", pythonpath=True, job_level=True))
    assert _scan(repo)["violations"] == []


def test_workflow_level_pythonpath_is_enough(tmp_path):
    repo = _mini_repo(tmp_path)
    wf = _workflow("tools/worker.py", pythonpath=False).replace(
        "jobs:\n", "env:\n  PYTHONPATH: ${{ github.workspace }}\njobs:\n", 1
    )
    _write(repo / ".github" / "workflows" / "good.yml", wf)
    assert _scan(repo)["violations"] == []


def test_python_dash_m_is_exempt(tmp_path):
    repo = _mini_repo(tmp_path)
    _write(repo / ".github" / "workflows" / "mod.yml",
           _workflow("-m tools.worker", pythonpath=False))
    assert _scan(repo)["violations"] == []


def test_script_that_bootstraps_sys_path_is_exempt(tmp_path):
    repo = _mini_repo(tmp_path)
    _write(repo / "tools" / "guarded.py", """
        import sys
        from pathlib import Path

        sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
        from tools.helper import VALUE
        print(VALUE)
        """)
    _write(repo / ".github" / "workflows" / "guarded.yml",
           _workflow("tools/guarded.py", pythonpath=False))
    assert _scan(repo)["violations"] == []


def test_bootstrap_that_only_adds_its_own_dir_is_not_enough(tmp_path):
    repo = _mini_repo(tmp_path)
    _write(repo / "tools" / "halfguard.py", """
        import os
        import sys

        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        from tools.helper import VALUE
        print(VALUE)
        """)
    _write(repo / ".github" / "workflows" / "half.yml",
           _workflow("tools/halfguard.py", pythonpath=False))
    assert len(_scan(repo)["violations"]) == 1


def test_sibling_import_needs_no_pythonpath(tmp_path):
    repo = _mini_repo(tmp_path)
    _write(repo / "tools" / "localsib.py", "import helper\nprint(helper.VALUE)\n")
    _write(repo / ".github" / "workflows" / "localsib.yml",
           _workflow("tools/localsib.py", pythonpath=False))
    assert _scan(repo)["violations"] == []


def test_third_party_import_needs_no_pythonpath(tmp_path):
    repo = _mini_repo(tmp_path)
    _write(repo / "tools" / "third.py", "import requests\nprint(requests)\n")
    _write(repo / ".github" / "workflows" / "third.yml",
           _workflow("tools/third.py", pythonpath=False))
    assert _scan(repo)["violations"] == []


def test_missing_script_is_not_a_violation(tmp_path):
    repo = _mini_repo(tmp_path)
    _write(repo / ".github" / "workflows" / "missing.yml",
           _workflow("tools/generated_at_runtime.py", pythonpath=False))
    result = _scan(repo)
    assert result["violations"] == []
    assert result["invocations_with_missing_script"] == 1


# ---------------------------------------------------------------------------
# CLI behaviour
# ---------------------------------------------------------------------------
def _run_tool(repo: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(TOOL), "--repo", str(repo)],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )


def test_cli_exit_codes(tmp_path):
    repo = _mini_repo(tmp_path)
    _write(repo / ".github" / "workflows" / "bad.yml", _workflow("tools/worker.py", pythonpath=False))
    bad = _run_tool(repo)
    assert bad.returncode == 1, bad.stdout + bad.stderr
    assert "tools/worker.py" in bad.stdout
    assert "PYTHONPATH" in bad.stdout

    _write(repo / ".github" / "workflows" / "bad.yml", _workflow("tools/worker.py", pythonpath=True))
    good = _run_tool(repo)
    assert good.returncode == 0, good.stdout + good.stderr


# ---------------------------------------------------------------------------
# the real repository
# ---------------------------------------------------------------------------
@pytest.mark.skipif(not (REPO / ".github" / "workflows").is_dir(), reason="no workflows")
def test_real_repository_is_clean():
    result = _scan(REPO)
    assert result["python_invocations_checked"] > 100, result["python_invocations_checked"]
    assert result["violations"] == [], (
        "these steps would print \"No module named '<pkg>'\" and skip their work:\n"
        + "\n".join(
            "%s: %s -> %s" % (v["workflow"], v["script"], v["missing_root_packages"])
            for v in result["violations"]
        )
    )


def test_real_repository_guard_fails_when_pythonpath_is_stripped(tmp_path):
    """A repo-package-as-script step is detected when PYTHONPATH is stripped.

    The fixture is SYNTHESISED, not copied from the live repository. It used to
    copy ``signal_aggregator/send_health_score.py``; once that file was fixed the
    test failed with ``1 invocation(s) checked, 0 violation(s)`` - it was asserting
    that the repository still contained a bug, so fixing the bug turned main red
    (run 48217150313, 2026-12-09). The guard's behaviour must be pinned
    independently of whether the real repo is currently clean.
    """
    repo = tmp_path / "repo"
    _write(repo / "signal_aggregator" / "__init__.py", "")
    # A script inside a repo-root package that imports that same package: run as
    # `python signal_aggregator/x.py`, sys.path[0] is signal_aggregator/, so the
    # absolute import fails unless PYTHONPATH carries the repo root.
    _write(repo / "signal_aggregator" / "send_health_score.py",
           "from signal_aggregator.picks_router import PicksRouter\nprint(PicksRouter)\n")
    _write(repo / "signal_aggregator" / "picks_router.py", "class PicksRouter:\n    pass\n")

    _write(repo / ".github" / "workflows" / "stripped.yml",
           _workflow("signal_aggregator/send_health_score.py", pythonpath=False))
    stripped = _run_tool(repo)
    assert stripped.returncode == 1, stripped.stdout + stripped.stderr
    assert "signal_aggregator" in stripped.stdout

    _write(repo / ".github" / "workflows" / "stripped.yml",
           _workflow("signal_aggregator/send_health_score.py", pythonpath=True))
    with_pp = _run_tool(repo)
    assert with_pp.returncode == 0, with_pp.stdout + with_pp.stderr

