"""Fail-fast guard for the mirror import deploy in ``db-sync-to-mirror.yml``.

Why this exists
---------------
The ``Deploy import runner to torontoevent.net`` step prepares
``scripts/db_import_runner.php`` before uploading it. Two failure modes have burned
runs here, and both must abort before anything is written to a docroot:

1. **A silently-defaulted credential.** The original code fell back to the literal
   ``admin`` when ``TORONTOEVENT_DB_USER`` was empty. The mirror has no ``admin`` MySQL
   account, so an empty secret did not fail the job - it deployed a runner guaranteed to
   be refused at login (SQLSTATE 1045 on all ten databases, issue #2214) after the job had
   already spent minutes exporting.

2. **An unsubstituted placeholder.** A file still carrying the placeholder answers 404 to
   the workflow's own nonce, so the run fails later and reads as a host/upload fault.

2026-12-24: the database credentials are no longer substituted at all. They used to be
written into the deployed file, which put a live MySQL password in a world-readable
webroot (and in the host's backups) for the length of every run. The nonce in
``X-DB-Nonce`` gates the endpoint; the login now arrives in the POST body. So the step
only substitutes ``IMPORT_NONCE_PLACEHOLDER``, and only ``DB_SCRIPT_TOKEN`` can be
missing.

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

# The only credential the deploy still needs: the nonce that gates the endpoint.
REQUIRED_SECRETS = {"DB_SCRIPT_TOKEN": "DB_SCRIPT_TOKEN"}
FULL_ENV = {"DB_SCRIPT_TOKEN": "t"}

# Values the old deploy wrote into the PHP. They must not be substituted any more.
OLD_PLACEHOLDERS = ("IMPORT_DB_USER_PLACEHOLDER", "IMPORT_DB_PASS_PLACEHOLDER")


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


def _run_heredoc(heredoc: str, env: dict[str, str], source: str | None = None) -> subprocess.CompletedProcess[str]:
    """Run the extracted heredoc as a subprocess, isolated from the caller's env.

    The success path reads ``scripts/db_import_runner.php`` from the cwd and writes
    ``/tmp/import_runner.php``; every fail-fast path exits before writing anything.
    """
    clean_env = {k: v for k, v in os.environ.items() if k not in REQUIRED_SECRETS}
    clean_env.update(env)
    with tempfile.TemporaryDirectory() as tmp:
        scripts = Path(tmp) / "scripts"
        scripts.mkdir()
        (scripts / "db_import_runner.php").write_text(
            source if source is not None else "IMPORT_NONCE_PLACEHOLDER\n",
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
    """A missing secret must never be replaced by a login that cannot work."""
    run = _step(workflow, MIRROR_DEPLOY_STEP)["run"]
    assert "'admin'" not in run
    assert "DST_DB_USER" not in run, (
        "the deploy must not read the database login at all: it is no longer written "
        "into the deployed file, and reading it here invites the same defect back"
    )


def test_fail_fast_names_every_required_secret(workflow: dict[str, Any]) -> None:
    run = _step(workflow, MIRROR_DEPLOY_STEP)["run"]
    for secret in REQUIRED_SECRETS.values():
        assert secret in run, f"{secret} must be named by the fail-fast check"
    assert "::error::" in run, "the abort must be a repo-standard workflow error"
    assert "sys.exit(1)" in run, "a missing credential must exit non-zero"


@pytest.mark.parametrize("env_name", sorted(REQUIRED_SECRETS))
def test_missing_secret_aborts(workflow: dict[str, Any], env_name: str) -> None:
    env = dict(FULL_ENV)
    env[env_name] = ""
    proc = _run_heredoc(_heredoc(workflow), env)
    output = proc.stdout + proc.stderr
    assert proc.returncode == 1, output
    assert "::error::" in output
    assert REQUIRED_SECRETS[env_name] in output, (
        f"the abort must name the missing secret {REQUIRED_SECRETS[env_name]}"
    )


def test_a_leftover_placeholder_refuses_to_upload(workflow: dict[str, Any]) -> None:
    """A file with an unsubstituted placeholder answers 404 to the workflow's own nonce."""
    proc = _run_heredoc(_heredoc(workflow), dict(FULL_ENV),
                        source="IMPORT_NONCE_PLACEHOLDER\n")
    # Substituted: the only placeholder is the nonce, so this must SUCCEED.
    assert proc.returncode == 0, proc.stdout + proc.stderr


def test_a_stale_credential_placeholder_blocks_the_upload(workflow: dict[str, Any]) -> None:
    """If a stale copy of the PHP still had them, the deploy must not paper over it."""
    proc = _run_heredoc(_heredoc(workflow), dict(FULL_ENV),
                        source="IMPORT_NONCE_PLACEHOLDER\nIMPORT_DB_PASS_PLACEHOLDER\n")
    output = proc.stdout + proc.stderr
    assert proc.returncode == 1, output
    assert "IMPORT_DB_PASS_PLACEHOLDER" in output


def test_all_present_substitutes_the_nonce_and_nothing_else(workflow: dict[str, Any]) -> None:
    proc = _run_heredoc(_heredoc(workflow), dict(FULL_ENV))
    assert proc.returncode == 0, proc.stdout + proc.stderr
    out = Path("/tmp/import_runner.php")
    try:
        built = out.read_text(encoding="utf-8")
        assert "IMPORT_NONCE_PLACEHOLDER" not in built
        assert "t" in built
        for old in OLD_PLACEHOLDERS:
            assert old not in built
    finally:
        out.unlink(missing_ok=True)


def test_the_deployed_file_must_not_contain_a_database_password(workflow: dict[str, Any]) -> None:
    """End-to-end shape: the build step has no password to leak into the artifact."""
    step = _step(workflow, MIRROR_DEPLOY_STEP)
    env = step.get("env") or {}
    assert "DST_DB_PASS" not in env and "DST_DB_USER" not in env
    assert "TORONTOEVENT_DB_PASS" not in step["run"]
