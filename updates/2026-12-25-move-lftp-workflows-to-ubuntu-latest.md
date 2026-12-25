# Move lftp ops workflows off gx10 to GitHub-hosted runners

Date: 2026-12-25
Refs: #2741 (torontoevent.net/GoDaddy unreachable from this network's egress)

## Why

`torontoevent.net` (GoDaddy, 132.148.176.163) and the GoDaddy MySQL host time
out from the gx10 pool's egress on 21/80/443/3306, while GitHub-hosted runners
reach them. `tests/test_ftp_deploys_on_hosted_runners.py` already pins the FTP
deploy fleet to `ubuntu-latest`; three lftp-based ops workflows were missed.

## What changed

- `deploy-fte-index.yml` -> `ubuntu-latest` (uses Python `ftplib`, no lftp).
- `docroot-retire.yml` -> `ubuntu-latest` + `apt-get install lftp` step.
- `ops-htaccess-audit.yml` -> `ubuntu-latest` + `apt-get install lftp` step.
- `tests/test_ftp_deploys_on_hosted_runners.py`: the three names added to
  `MOVED`, plus a `test_db_backup_email_stays_on_gx10` exemption.

## Deliberately not moved

`db-backup-email.yml` stays on `[self-hosted, gx10]`: it connects directly to
the GoDaddy cPanel MySQL host, whose credentials are restricted by source IP,
and only the gx10 static IP is allowlisted. It is currently red because that
host is unreachable from this network - an external block, not repo code.
