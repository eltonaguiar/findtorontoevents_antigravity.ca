# 2026-12-25 — Move active FTP deploy workflows off the self-hosted gx10 pool

**Card:** Home-128 (issue #2576, GHA failure digest)
**Branch:** `fix/godaddy-ftp-hosted-runners`

## What was broken

The failure digest (issue #2576) showed the same live failures repeating on `main`:
every FTP deploy that talks to `torontoevent.net` (GoDaddy, `132.148.176.163`) was
timing out, and the jobs were all queued on the self-hosted `gx10` pool:

| Workflow | Latest log evidence |
|---|---|
| Deploy FindCryptoPairs to FTP | attempts 1-3 `timed out` (run 51687883812, 51694718185, 51703864593) |
| Deploy Battleground to FTP | `FTP failed: timed out` (run 51692689185, 51683535486, 51699165212) |
| DB sync: reap temp PHP scripts | `EOF timed out` reaping the torontoevent.net mirror (run 51693997907, 51688589372, 51689738026, 51705181835) |
| [torontoevent.net] Rapid Validation Engine | `curl: (28)` on FTP upload to GoDaddy (run 51682587337, 51690401261, 51698191669) |
| Deploy FC API Hotfix (3 domains) | `Deploy to *** (GoDaddy)` connect attempt 1-3 `timed out` (run 51683249846, 51679566026, 51678086309) |
| Run Backtests & Deploy Dashboards / [torontoevent.net] Run Backtests & Deploy Dashboards | `TimeoutError: timed out` on the GoDaddy FTP connect (run 51680140899, 51680141188) |
| DB Sync: findtorontoevents.ca → torontoevent.net | `put /tmp/import_runner.php: Fatal error: max-retries exceeded` (run 51673757121) |

All of these jobs ran on the self-hosted `gx10` runners
(`runs-on: [self-hosted, gx10]` or `runs-on: ${{ vars.ACTIONS_RUNNER_LABEL || 'ubuntu-latest' }}`
with repo variable `ACTIONS_RUNNER_LABEL=gx10`).

Direct probe from this workstation and from gx10 at 2026-12-25T00:46-02:09Z:

```
torontoevent.net 21  FAIL TimeoutError
torontoevent.net 80  FAIL TimeoutError
torontoevent.net 443 FAIL TimeoutError
findtorontoevents.ca 21/80/443 OK
tdotevent.ca 21/80/443 OK
```

`torontoevent.net` resolves to `132.148.176.163` and the failure is a SYN blackhole from
the operator/gx10 egress (`142.126.185.227`), not a credential problem. The repo's
2026-12-21 rule ("a workflow that really uploads over FTP stays on gx10 while it works",
`updates/2026-12-21-move-ftp-mention-workflows-off-gx10.md`) was written when the FTP
host only worked from that path. It no longer does.

## Why the fix is runner routing, not more retries

GitHub-hosted runners are the only path that still reaches the GoDaddy host. Proof in
this repo's own runs:

- `mirror-site.yml` runs on `ubuntu-latest` and **succeeded** on 2026-12-24 (run
  51695815200): its "Upload to *** (GoDaddy FTP)" step transferred 384 files and printed
  `Upload to torontoevent.net complete`.
- `mysql-trading-sync.yml` runs on `ubuntu-latest` and **succeeded** on 2026-12-25 (run
  51698018115): `[OK] Connected to MySQL (mysql.50webs.com)`.

So both the GoDaddy FTP host and the 50webs MySQL host are reachable from GitHub-hosted
runners. Retrying on gx10 only re-hits the blackholed path.

## What changed

18 workflow files: every active workflow that performs FTP deploys or FTP-based
docroot checks and was still pinned to gx10 was switched to `runs-on: ubuntu-latest`:

| File | Previous `runs-on` |
|---|---|
| `deploy-battleground-ftp.yml` | `[self-hosted, gx10]` |
| `deploy-findcryptopairs-ftp.yml` | `[self-hosted, gx10]` |
| `deploy-fc-frontend.yml` | `[self-hosted, gx10]` |
| `deploy-friendtracker.yml` | `[self-hosted, gx10]` |
| `torontoevent-deploy-live-monitor.yml` | `[self-hosted, gx10]` |
| `deploy-alpha-dashboard.yml` | `[self-hosted, gx10]` |
| `torontoevent-deploy-competition.yml` | `[self-hosted, gx10]` |
| `deploy-competition-to-site.yml` | `[self-hosted, gx10]` |
| `deploy-fc-api-hotfix.yml` | `${{ vars.ACTIONS_RUNNER_LABEL \|\| 'ubuntu-latest' }}` |
| `torontoevent-rapid-validation.yml` | `${{ vars.ACTIONS_RUNNER_LABEL \|\| 'ubuntu-latest' }}` |
| `db-sync-tmp-reaper.yml` | `${{ vars.ACTIONS_RUNNER_LABEL \|\| 'ubuntu-latest' }}` |
| `backtest-and-deploy.yml` | `${{ vars.ACTIONS_RUNNER_LABEL \|\| 'ubuntu-latest' }}` |
| `torontoevent-backtest-and-deploy.yml` | `${{ vars.ACTIONS_RUNNER_LABEL \|\| 'ubuntu-latest' }}` |
| `torontoevent-deploy-riseoftheclaw.yml` | `${{ vars.ACTIONS_RUNNER_LABEL \|\| 'ubuntu-latest' }}` |
| `db-sync-to-mirror.yml` | `${{ vars.ACTIONS_RUNNER_LABEL \|\| 'ubuntu-latest' }}` |
| `incubator-pipeline.yml` | `${{ vars.ACTIONS_RUNNER_LABEL \|\| 'ubuntu-latest' }}` |
| `riseoftheclaw-weekly-backtest.yml` | `${{ vars.ACTIONS_RUNNER_LABEL \|\| 'ubuntu-latest' }}` |
| `kimi-feb172026-live.yml` | `${{ vars.ACTIONS_RUNNER_LABEL \|\| 'ubuntu-latest' }}` |

Nothing else changed in these files (step bodies, triggers, secrets and timeouts are
untouched). The reused-workspace reset/recover steps are harmless no-ops on a fresh
hosted checkout and were kept.

`docroot-retire.yml`'s existing reused-workspace warning was also fixed to silence the
repo's single blocking Q7 finding (`gha-quality-framework` was failing on it): the
`lftp ... || true` line is followed by `tools/ftp_docroot_retire.py check`, whose exit
code is what sets `rc=1` and fails the step, so the step now carries the repo's
`# gate-compensated:` declaration (same idiom as `deals-refresh.yml`).

New regression test: `tests/test_ftp_deploys_on_hosted_runners.py` pins the 18
workflows to `ubuntu-latest` and asserts `mirror-site.yml` (the proven hosted FTP deploy)
stays on `ubuntu-latest`.

## What is NOT fixed by this change

- **The GoDaddy host outage itself** (`torontoevent.net` port 21/80/443 blackholed from
  this network) is host-side/network-side. From outside the network check-host.net nodes
  still reach it (TCP 21/443 connect, `https://torontoevent.net/` 301, `/fc/api/status.php`
  200) while the fleet's egress `142.126.185.227` and gx10 time out. This change moves
  the deploys to the path that works; it cannot repair the GoDaddy edge.
- **`deploy-fc-api-hotfix`'s `google_client_id.php no client_id`** check: the `GOOGLE_CLIENT_ID`
  secret read by that workflow is empty in this run's env, so the GoDaddy `.env` has no
  `GOOGLE_CLIENT_ID` line. `config.php` has a hardcoded fallback client_id, but
  `google_client_id.php` only reads env / `GOOGLE_CLIENT_ID` constant without requiring
  `config.php`. Separate issue (owner secret/config decision, not runner routing).
- **`statistical_validation.yml`**: `only 504 signals, need 1000`. The input file
  `alpha_engine/data/closed_picks.json` had 504 rows at run time (1813 as of 2026-12-25T02:00Z
  after the outcome resolver ran), so the next scheduled run may pass; no code change made here.

## Verification

Commands run after the last edit:

- `python -m pytest tests/test_ftp_deploys_on_hosted_runners.py
  tests/test_workflow_lint_gate.py tests/test_action_pin_baseline.py
  tests/test_concurrency_queue_policy.py tests/test_schedule_guard_invariant.py
  tests/test_db_sync_tmp_reaper.py tests/test_db_sync_verify_retry.py
  tests/test_db_sync_lftp_network_budget.py tests/test_db_sync_lftp_bounded.py
  tests/test_db_sync_ftp_credential_pairing.py tests/test_deploy_covers_fixed_endpoints.py
  tests/test_deploy_fc_api_lists_unique.py tests/test_riseoftheclaw_not_deployed_red.py -q`
  → **137 passed**
- `actionlint -no-color -shellcheck= -config-file .github/actionlint.yaml <each changed workflow>`
  → exit 0, no output (the full-repo actionlint has 6 pre-existing `if: false` findings in
  unrelated files: alpha-engine-live.yml, claude-gainer-ml-live.yml x2, momentum-tracker.yml,
  quan-engine-live.yml, signal-quality-monitor.yml).
- `python tools/gha_quality_framework.py --self-test` → `SELF-TEST PASS`
- `python tools/gha_quality_framework.py --check --baseline GHACTIONS_LIVE/gha_quality_baseline.json`
  → exit 0, `0 NEW blocking violation(s) of 0 total` (was 1 NEW Q7 in `docroot-retire.yml`).
- `python scripts/lint_workflow_masking.py --fail-on-new` → exit 0,
  `65 workflows with continue-on-error; 13 silent (13 baselined, 0 NEW)`.
- `python -c "import yaml; ..."` → every changed workflow parses as YAML.

Not run locally: an actual workflow run of the changed files (requires pushing to main and
GitHub Actions dispatch). The runner-routing proof is the existing hosted `mirror-site.yml`
run 51695815200 and `mysql-trading-sync.yml` run 51698018115; the next scheduled run of
each changed workflow after merge is the confirmation.
