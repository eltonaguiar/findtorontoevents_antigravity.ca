"""Fail-fast guard for the mirror import credentials in ``db-sync-to-mirror.yml``.

Why this exists
---------------
The ``Deploy import runner to torontoevent.net`` step substitutes
``secrets.TORONTOEVENT_DB_USER`` / ``secrets.TORONTOEVENT_DB_PASS`` /
``secrets.DB_SCRIPT_TOKEN`` into ``scripts/db_import_runner.php``. The original
code silently defaulted the import user to the literal ``admin`` when the
secret was empty::

    db_user = os.environ.get('DST_DB_USER', 'admin')

The mirror (torontoevent.net, a cPanel/MariaDB host) has no ``admin`` MySQL
account, so an empty or missing secret did not fail the job — it deployed a
runner that is *guaranteed* to be refused at login (SQLSTATE 1045 on all ten
databases, issue #2214) after the job already spent minutes exporting. A wrong
default that can never succeed must fail fast instead of wasting a run.

Invocation: ``python -m pytest tests/test_db_sync_import_failfast.py -v``
"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import textwrap
from pathlib import Path
from typing import Any

import pytest
import yaml

WORKFLOW = (
    Path(__file__).resolve().parents[1]
    / ".github"
    / "workflows"
    / "db-sync-to-mirror.yml"
)

MIRROR_DEPLOY_STEP = "Deploy import runner to torontoevent.net"

# The env var the step's Python reads -> the repo secret name the abort names.
ENV_TO_SECRET = {
    "DST_DB_USER": "TORONTOEVENT_DB_USER",
    "DST_DB_PASS": "TORONTOEVENT_DB_PASS",
    "DB_SCRIPT_TOKEN": "DB_SCRIPT_TOKEN",
}

# A fully-populated credential set (values are opaque stand-ins, never real).
FULL_ENV = {"DST_DB_USER": "u", "DST_DB_PASS": "p", "DB_SCRIPT_TOKEN": "t"}


@pytest.fixture(scope="module")
def workflow() -> dict[str, Any]:
    return yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))


def _step(workflow: dict[str, Any], name: str) -> dict[str, Any]:
    for job in workflow["jobs"].values():
        for step in job.get("steps", []):
            if step.get("name") == name:
                return step
    raise AssertionError(f"step {name!r} is missing from {WORKFLOW.name}")


def _python_heredoc(run: str) -> str:
    """Return the dedented body of the step's first ``python3 - <<'PYEOF'`` heredoc."""
    marker = "python3 - <<'PYEOF'"
    start = run.index(marker) + len(marker)
    end = run.index("PYEOF", start)
    return textwrap.dedent(run[start:end].strip("\n"))


def _heredoc(workflow: dict[str, Any]) -> str:
    return _python_heredoc(_step(workflow, MIRROR_DEPLOY_STEP)["run"])


def _run_heredoc(heredoc: str, env: dict[str, str]) -> subprocess.CompletedProcess[str]:
    """Run the extracted heredoc as a subprocess, isolated from the caller's env.

    The success path reads ``scripts/db_import_runner.php`` from the cwd and
    writes ``/tmp/import_runner.php``; the fail-fast path exits before either.
    """
    clean_env = {k: v for k, v in os.environ.items() if k not in ENV_TO_SECRET}
    clean_env.update(env)
    with tempfile.TemporaryDirectory() as tmp:
        scripts = Path(tmp) / "scripts"
        scripts.mkdir()
        (scripts / "db_import_runner.php").write_text(
            "IMPORT_TOKEN_PLACEHOLDER\n"
            "IMPORT_DB_USER_PLACEHOLDER\n"
            "IMPORT_DB_PASS_PLACEHOLDER\n",
            encoding="utf-8",
        )
        return subprocess.run(
            [sys.executable, "-c", heredoc],
            cwd=tmp,
            env=clean_env,
            capture_output=True,
            text=True,
            timeout=30,
        )


def test_no_admin_fallback(workflow: dict[str, Any]) -> None:
    """The import user must not silently fall back to ``admin``."""
    run = _step(workflow, MIRROR_DEPLOY_STEP)["run"]
    assert "os.environ.get('DST_DB_USER', 'admin')" not in run, (
        "a missing DST_DB_USER must not default to 'admin' (not a valid "
        "MySQL account on the torontoevent.net mirror)"
    )
    assert "db_user = os.environ.get('DST_DB_USER', '')" in run, (
        "DST_DB_USER must be read with an empty default so an absent secret "
        "reaches the fail-fast check instead of a wrong login"
    )


def test_fail_fast_names_every_required_secret(workflow: dict[str, Any]) -> None:
    """The fail-fast message names all three required secrets (values never)."""
    run = _step(workflow, MIRROR_DEPLOY_STEP)["run"]
    for secret in ENV_TO_SECRET.values():
        assert secret in run, f"{secret} must be named by the fail-fast check"
    assert "::error::" in run, "the abort must be a repo-standard workflow error"
    assert "sys.exit(1)" in run, "a missing credential must exit non-zero"


@pytest.mark.parametrize("env_name", sorted(ENV_TO_SECRET))
def test_missing_secret_aborts(workflow: dict[str, Any], env_name: str) -> None:
    """An empty value for any required import credential aborts with its name."""
    env = dict(FULL_ENV)
    env[env_name] = ""
    proc = _run_heredoc(_heredoc(workflow), env)
    output = proc.stdout + proc.stderr
    assert proc.returncode == 1, output
    assert "::error::" in output
    assert ENV_TO_SECRET[env_name] in output, (
        f"the abort must name the missing secret {ENV_TO_SECRET[env_name]}"
    )


def test_all_present_preserves_existing_behavior(workflow: dict[str, Any]) -> None:
    """With all credentials present, the runner is built exactly as before."""
    proc = _run_heredoc(_heredoc(workflow), dict(FULL_ENV))
    assert proc.returncode == 0, proc.stdout + proc.stderr
    out = Path("/tmp/import_runner.php")
    try:
        built = out.read_text(encoding="utf-8")
        assert "IMPORT_TOKEN_PLACEHOLDER" not in built
        assert "IMPORT_DB_USER_PLACEHOLDER" not in built
        assert "IMPORT_DB_PASS_PLACEHOLDER" not in built
        assert "u" in built and "p" in built and "t" in built
    finally:
        out.unlink(missing_ok=True)
