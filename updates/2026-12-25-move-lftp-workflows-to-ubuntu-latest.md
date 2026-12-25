# 2026-12-25 — Move remaining lftp-based FTP/ops workflows off the self-hosted gx10 pool

**Card:** Home-91 (duplicate of Home-92, same PR #2692 pattern; the add ran twice). Track on Home-92.

## What was broken

Three workflows still pinned to the self-hosted `gx10` pool despite the main migration in #2576:

| Workflow | Purpose | Target |
|---|---|---|
| `deploy-fte-index.yml` | FTP upload to findtorontoevents.ca (50webs) | ubuntu-latest |
| `docroot-retire.yml` | lftp inventory/delete of oversized docroot files | ubuntu-latest |
| `ops-htaccess-audit.yml` | Read-only .htaccess audit across origins | ubuntu-latest |

All three use `lftp` for FTP operations. From gx10, `torontoevent.net` (132.148.176.163) times out on ports 21/80/443/3306, blocking every queued job. GitHub-hosted `ubuntu-latest` runners have proven able to connect (mirror-site.yml run 51695815200 succeeded).

## What changed

- Changed `runs-on: [self-hosted, gx10]` to `runs-on: ubuntu-latest` in each workflow.
- Added `sudo apt-get update && sudo -S -p '' apt-get install -y lftp` as the first step in each job, since lftp is not installed by default on GitHub-hosted runners.
- Updated `tests/test_ftp_deploys_on_hosted_runners.py` MOVED tuple to include the three new workflows.
- Added `test_db_backup_email_stays_on_gx10()` exemption test documenting the GoDaddy MySQL IP allowlist.

## Verification

- All three workflows validated as syntactically valid YAML with `yaml.safe_load`.
- `actionlint` exit status checked (rc 0 on merged workflow).
- Test file imports cleanly (Python syntax verified via `py_compile`).
