"""Credential-pairing guard for ``.github/workflows/db-sync-to-mirror.yml``.

Why this exists
---------------
The workflow logs into three different FTP servers, and the repo keeps three
independent host/user/password secret families for them:

======================  =========================================
host secret             matching credential secrets
======================  =========================================
``FTP_HOST``            ``FTP_USERNAME_50WEBS`` / ``FTP_PASSWORD_50WEBS``
``FTP_SERVER``          ``FTP_USER`` / ``FTP_PASS``
``FTPGODADDYHOST_TE_DOTNET``  ``FTPGODADDYUSER`` / ``FTPGODADDYPASS``
======================  =========================================

The pairs are not interchangeable. Pairing ``FTP_HOST`` with
``FTP_USER``/``FTP_PASS`` makes lftp answer::

    cd: Login failed: 530 Login authentication failed

which reads like a host outage but is a refused login (run 46796945037,
2026-12-02T02:41Z: the source upload died 9 s in, nothing was synced).

That happened because PR #1291 copied the whole workflow file in from a stale
branch, which silently reverted commit 054f042 ("source uploads use the 50WEBS
credential secrets") while adding an unrelated preflight step. A reviewer
looking at the preflight diff cannot see a credential change, so the guard has
to be a test rather than a comment.

Invocation: ``python -m pytest tests/test_db_sync_ftp_credential_pairing.py -v``
"""

from __future__ import annotations

import re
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
CLEANUP_STEP = "Clean up temp scripts from both servers"


@pytest.fixture(scope="module")
def workflow() -> dict[str, Any]:
    return yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))


def _job_steps(workflow: dict[str, Any]) -> list[dict[str, Any]]:
    steps: list[dict[str, Any]] = []
    for job in workflow["jobs"].values():
        steps.extend(job.get("steps", []))
    return steps


def _step(workflow: dict[str, Any], name: str) -> dict[str, Any]:
    for step in _job_steps(workflow):
        if step.get("name") == name:
            return step
    raise AssertionError(f"step {name!r} is missing from {WORKFLOW.name}")


def _env(step: dict[str, Any]) -> dict[str, str]:
    return step.get("env") or {}


def test_the_remaining_50webs_step_uses_the_50webs_pair(workflow: dict[str, Any]) -> None:
    """FTP_HOST authenticates only with the 50WEBS secrets.

    The origin has no upload step any more: the export runs on the runner instead of in
    a PHP file in the docroot (see tools/db_mirror_export.py), so the only thing this
    workflow still does to that host is the best-effort cleanup.
    """
    env = _env(_step(workflow, CLEANUP_STEP))
    assert env.get("FTP_HOST") == "${{ secrets.FTP_HOST }}"
    assert env.get("FTP_USER") == "${{ secrets.FTP_USERNAME_50WEBS }}"
    assert env.get("FTP_PASS") == "${{ secrets.FTP_PASSWORD_50WEBS }}"


def test_the_export_runner_php_is_no_longer_deployed(workflow: dict[str, Any]) -> None:
    """The export file carried the whole per-database credential map into a webroot."""
    names = [s.get("name", "") for job in workflow["jobs"].values()
             for s in job.get("steps", [])]
    assert not any("export runner" in n.lower() for n in names), names
    text = WORKFLOW.read_text(encoding="utf-8")
    assert "db_export_runner.php" not in text
    assert "DB_CREDENTIALS_JSON" in text, "the export must read creds from the secret"


def test_mirror_upload_uses_the_godaddy_pair(workflow: dict[str, Any]) -> None:
    env = _env(_step(workflow, MIRROR_DEPLOY_STEP))
    assert env.get("DST_FTP_HOST") == "${{ secrets.FTPGODADDYHOST_TE_DOTNET }}"
    assert env.get("DST_FTP_USER") == "${{ secrets.FTPGODADDYUSER }}"
    assert env.get("DST_FTP_PASS") == "${{ secrets.FTPGODADDYPASS }}"


def test_workflow_never_references_the_other_hosts_credentials(
    workflow: dict[str, Any],
) -> None:
    """``FTP_USER``/``FTP_PASS``/``FTP_SERVER`` belong to a different deploy.

    Any reference here is a stale-file copy: it re-introduces the 530 that run
    46796945037 died on, because those secrets are not valid on FTP_HOST.
    """
    text = WORKFLOW.read_text(encoding="utf-8")
    forbidden = re.compile(r"secrets\.FTP_(USER|PASS|SERVER)\s*\}\}")
    hit = forbidden.search(text)
    assert hit is None, (
        f"{hit.group(0)!r} is valid only against FTP_SERVER, never FTP_HOST; "
        "the source upload must use FTP_USERNAME_50WEBS/FTP_PASSWORD_50WEBS"
    )


def test_ftp_uploads_fail_loudly_and_name_a_refused_login(
    workflow: dict[str, Any],
) -> None:
    """A refused login must abort at the first command and explain itself.

    Without this the step printed the 530 twice (once at ``cd``, once at ``put``)
    with no hint that the credential pair, not the host, was wrong.
    """
    run = _step(workflow, MIRROR_DEPLOY_STEP)["run"]
    assert "set cmd:fail-exit yes" in run, "lftp must stop at the failing command"
    assert re.search(r"if ! (?:timeout \d+ )?lftp -f", run), (
        "lftp failure must be caught explicitly"
    )
    assert "530 Login authentication failed" in run, (
        "the failure message must name the 530/credential-pair cause"
    )
