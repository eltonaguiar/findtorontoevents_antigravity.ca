"""Regression tests: scripts invoked as `python path/to/file.py` must be able to
import repo-root packages.

Background (#1564): workflows ran plain scripts whose repo-root imports failed
silently because script mode puts the *script's* directory at ``sys.path[0]``, not
the repo root. Both failures were swallowed -- one by a bare ``except ImportError``
that substituted a pass-through lambda, one by a ``try/except Exception`` around a
whole feature -- so the steps exited 0 and looked healthy while doing less work.

Each test executes the script module in a subprocess with ``sys.path[0]`` forced to
the script's own directory, which is what ``python <script>`` does. The repo root is
therefore reachable only if the script puts it there itself.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]


def _run(code: str, timeout: int = 180) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-c", code],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        timeout=timeout,
    )


def _exec_module(script_rel: str) -> str:
    """Code snippet that executes `script_rel` as __main__-like module, script-mode path."""
    script_abs = (REPO_ROOT / script_rel).as_posix()
    script_dir = (REPO_ROOT / script_rel).parent.as_posix()
    return (
        "import importlib.util, sys\n"
        f"sys.path[0] = {script_dir!r}\n"
        f"spec = importlib.util.spec_from_file_location('probe_mod', {script_abs!r})\n"
        "mod = importlib.util.module_from_spec(spec)\n"
        "spec.loader.exec_module(mod)\n"
    )


def test_export_top_picks_puts_repo_root_on_path():
    """battleground/export_top_picks.py must bootstrap the repo root on import.

    Without it, `from alpha_engine.feed_hygiene import sanitize_active_picks` sits
    in a bare `except ImportError` that degrades to a pass-through lambda, so every
    exported pick skips hygiene while the step exits 0.
    """
    code = (
        _exec_module("battleground/export_top_picks.py")
        + f"print({str(REPO_ROOT)!r} in sys.path)\n"
    )
    result = _run(code)
    assert result.returncode == 0, f"script failed to load: {result.stderr[-2000:]}"
    assert result.stdout.strip().endswith("True"), (
        "export_top_picks.py no longer puts the repo root on sys.path; the "
        "alpha_engine.feed_hygiene import will silently degrade to a pass-through"
    )


def test_export_top_picks_feeds_real_hygiene_after_bootstrap():
    """After the bootstrap, the real sanitizer must be importable in that process."""
    code = (
        _exec_module("battleground/export_top_picks.py")
        + "from alpha_engine.feed_hygiene import sanitize_active_picks\n"
        + "print(sanitize_active_picks.__module__)\n"
    )
    result = _run(code)
    assert result.returncode == 0, f"feed_hygiene import failed: {result.stderr[-2000:]}"
    assert result.stdout.strip().endswith("feed_hygiene"), (
        f"expected the real sanitizer, got {result.stdout.strip()!r}"
    )


def test_generate_baby_dashboard_puts_repo_root_on_path():
    """incubator/backtest_team/generate_baby_strats_dashboard.py must do the same.

    Without it the EARLY_HATCH import raised ModuleNotFoundError, the surrounding
    `except Exception` swallowed it, and the promotion check never ran in CI.
    """
    code = (
        _exec_module("incubator/backtest_team/generate_baby_strats_dashboard.py")
        + f"print({str(REPO_ROOT)!r} in sys.path)\n"
        + "from incubator.testing.forward_test_tracker import EARLY_HATCH\n"
        + "print(type(EARLY_HATCH).__name__)\n"
    )
    result = _run(code)
    assert result.returncode == 0, (
        "dashboard generator can no longer import its EARLY_HATCH criteria in "
        f"script mode: {result.stderr[-2000:]}"
    )
    lines = result.stdout.strip().splitlines()
    assert lines[0].endswith("True"), "repo root missing from sys.path after import"
    assert lines[-1].endswith("EarlyHatchCriteria"), f"unexpected last line: {lines[-1]!r}"
