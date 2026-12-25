"""Active FTP deploy workflows must not be pinned to the self-hosted gx10 pool.

Why this exists (Home-128, issue #2576 digest):

* The failure digest's live reds on 2026-12-24/25 were dominated by FTP deploys
  that were *queued/started on the gx10 self-hosted pool* while ``torontoevent.net``
  was unreachable from this network (ports 21/80/443 time out from gx10 and from
  the operator workstation; check-host nodes worldwide still connect). Every
  workflow that runs on the pool is therefore blocked by the same host outage and
  by the gx10 queue, even when its 50webs target is healthy.
* FTP login from a GitHub-hosted runner is proven in this repo: ``mirror-site.yml``
  (``runs-on: ubuntu-latest``) run 51695815200 uploaded to torontoevent.net's
  GoDaddy FTP on 2026-12-25 (384 files, ``Upload to torontoevent.net complete``) and
  succeeded, and ``mysql-trading-sync.yml`` (``ubuntu-latest``) run 51698018115
  connected to mysql.50webs.com. The older "FTP stays on gx10" rule
  (updates/2026-12-21-move-ftp-mention-workflows-off-gx10.md) is therefore obsolete.

The test pins the `runs-on:` line of each workflow this change moves to
`ubuntu-latest`, so a later edit cannot quietly put them back on `gx10` or on the
`vars.ACTIONS_RUNNER_LABEL` variable (which currently equals `gx10`).
"""
from __future__ import annotations

from pathlib import Path

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
WORKFLOW_DIR = REPO_ROOT / ".github" / "workflows"

#: Active workflows that perform FTP deploys/checks and were pinned to gx10.
MOVED = (
    "deploy-battleground-ftp.yml",
    "deploy-findcryptopairs-ftp.yml",
    "deploy-fc-frontend.yml",
    "deploy-friendtracker.yml",
    "torontoevent-deploy-live-monitor.yml",
    "deploy-alpha-dashboard.yml",
    "torontoevent-deploy-competition.yml",
    "deploy-fc-api-hotfix.yml",
    "torontoevent-rapid-validation.yml",
    "db-sync-tmp-reaper.yml",
    "backtest-and-deploy.yml",
    "torontoevent-backtest-and-deploy.yml",
    "torontoevent-deploy-riseoftheclaw.yml",
    "incubator-pipeline.yml",
    "riseoftheclaw-weekly-backtest.yml",
    "kimi-feb172026-live.yml",
    "deploy-competition-to-site.yml",
    "db-sync-to-mirror.yml",
    "deploy-fte-index.yml",
    "docroot-retire.yml",
    "ops-htaccess-audit.yml",
)


def _job_runs_on(path: Path) -> list[str]:
    doc = yaml.safe_load(path.read_text(encoding="utf-8"))
    out: list[str] = []
    for job in (doc.get("jobs") or {}).values():
        if isinstance(job, dict) and job.get("runs-on") is not None:
            out.append(str(job["runs-on"]))
    return out


@pytest.mark.parametrize("name", MOVED)
def test_ftp_workflow_runs_on_github_hosted_runner(name: str) -> None:
    path = WORKFLOW_DIR / name
    assert path.is_file(), f"{name} moved; update this guard"
    labels = _job_runs_on(path)
    assert labels, f"{name} has no jobs with runs-on"
    for label in labels:
        assert label == "ubuntu-latest", (
            f"{name}: runs-on={label!r} — FTP deploys must stay on GitHub-hosted "
            "ubuntu-latest, not the gx10 pool (variable ACTIONS_RUNNER_LABEL=gx10)"
        )
        assert "gx10" not in label and "self-hosted" not in label




def test_db_backup_email_stays_on_gx10() -> None:
    """db-backup-email.yml must stay on gx10: it connects directly to GoDaddy MySQL
    (p3plzcpnl508313.prod.phx3.secureserver.net:3306), which is IP-allowlisted.
    GitHub-hosted runners have rotating IPs and cannot be whitelisted.
    """
    path = WORKFLOW_DIR / "db-backup-email.yml"
    assert path.is_file(), f"{path} exists"
    labels = _job_runs_on(path)
    # It should have runs-on containing gx10 (self-hosted, gx10)
    assert labels, f"{path} has no jobs with runs-on"
    # At least one label should contain gx10 or self-hosted
    has_gx10_or_sh = any('gx10' in label or 'self-hosted' in label for label in labels)
    assert has_gx10_or_sh, (
        f"db-backup-email.yml: runs-on={labels!r} — expected to stay on gx10 "
        f"for direct GoDaddy MySQL access (IP allowlisted); "
        f"no gx10/self-hosted label found. "
        f"If moved to ubuntu-latest, the MySQL IP allowlist would need updating."
    )
def test_mirror_site_is_the_proven_hosted_ftp_deploy() -> None:
    """The evidence this change relies on: mirror-site.yml runs on ubuntu-latest."""
    assert _job_runs_on(WORKFLOW_DIR / "mirror-site.yml") == ["ubuntu-latest"]
