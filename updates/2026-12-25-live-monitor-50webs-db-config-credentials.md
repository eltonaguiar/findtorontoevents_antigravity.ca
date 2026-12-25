# 2026-12-25 — `[torontoevent.net] Deploy Live Monitor APIs` failed on the 50webs `db_config.php` step: `DB_PASSWORDS_JSON` is not a repo secret

**Card:** Home-149
**Workflow:** `.github/workflows/torontoevent-deploy-live-monitor.yml`
**Failing run:** 51720931777 (2026-12-25T03:59:22Z, head `477486235a33`, event `push`)
**Earlier failure:** 51676015487 (2026-12-24T22:11:00Z, head `eea0ecd2280737fc865dca1bfc124d3a2a06111f`)

## What was broken

The `push:` run 51720931777 failed in the step **"Deploy live-monitor/api/ to findtorontoevents.ca (50webs)"**
(step 5 of 7; steps 6-7 skipped). The two earlier steps — "Write db_config.php with torontoevent.net
credentials" (GoDaddy) and "Deploy all live-monitor/api/ PHP files to torontoevent.net" — succeeded.

The step's python heredoc, line 2 (`.github/workflows/torontoevent-deploy-live-monitor.yml:195` before the fix):

```python
creds       = json.loads(os.environ['DB_PASSWORDS_JSON'])
...
stocks_pw   = creds['stocks']
sports_pw   = creds['sportsbet']
```

Run log (masked by GitHub, never a value):

```
deploy  Deploy live-monitor/api/ to findtorontoevents.ca (50webs)  === Writing 50webs db_config.php ===
deploy  Deploy live-monitor/api/ to findtorontoevents.ca (50webs)  Traceback (most recent call last):
deploy  Deploy live-monitor/api/ to findtorontoevents.ca (50webs)    File "<stdin>", line 2, in <module>
deploy  Deploy live-monitor/api/ to findtorontoevents.ca (50webs)      raise JSONDecodeError("Expecting value", s, err.value) from None
deploy  Deploy live-monitor/api/ to findtorontoevents.ca (50webs)  json.decoder.JSONDecodeError: Expecting value: line 1 column 1 (char 0)
deploy  Deploy live-monitor/api/ to findtorontoevents.ca (50webs)  ##[error]Process completed with exit code 1.
```

The same step's env block in the run log shows `DB_PASSWORDS_JSON: ` (empty).

## Root cause

`secrets.DB_PASSWORDS_JSON` does not exist on the repository, so `${{ secrets.DB_PASSWORDS_JSON }}`
evaluates to the empty string and `json.loads('')` raises `JSONDecodeError`.

Evidence:

- `gh api repos/eltonaguiar/findtorontoevents_antigravity.ca/actions/secrets --paginate --jq '.secrets[].name'`
  → 79 secret names; `DB_PASSWORDS_JSON` is **not** among them. Present DB secrets:
  `DB_PASS_BACKTESTS`, `DB_PASS_BACKUPS`, `DB_PASS_STOCKS`, `DB_STOCKS_PASSWORD`,
  `MYSQL_PASSWORD`, `AUDIT_DB_PASS`, `SPORTS_DB_PASS`, `RAPID_VALIDATION_DB_PASS`,
  `FINDTORONTOEVENTS_DB_CREDENTIALS`, `TORONTOEVENT_DB_PASS`, `TORONTOEVENT_DB_USER`.
- `gh api repos/eltonaguiar/findtorontoevents_antigravity.ca/environments` → `copilot`, `github-pages`;
  no environment-level `DB_PASSWORDS_JSON` either (`gh secret list --env copilot` prints nothing).
- `gh api orgs/eltonaguiar/actions/secrets` → 404 (the account is not an org), so there is no org-level secret.
- The same emptiness is visible in other runs of other workflows today: `audit3-ledger.yml` run 51695863464 has
  `DB_PASSWORDS_JSON: ` (empty) while `DB_PASS_STOCKS: ***` is set, and `forward-observations-ingest.yml`
  run 51696962461 shows the same pair.
- This was already recorded in the repo before this failure: `updates/2026-12-22-db-backup-credentials-and-guard-exit-codes.md`
  ("`DB_PASSWORDS_JSON` must be added as a repository secret") and
  `.github/workflows/ops-db-egress-probe-hosted.yml` lines 28-33 ("The DB_PASSWORDS_JSON secret is
  referenced in workflow files but is not among the repository's secrets").

Why did the last green run (49916807382, 2026-12-16) pass? Its commit `a7ecfe84d22f` is no longer an
ancestor of `main`, and the 50webs deploy step was later (re)introduced into
`torontoevent-deploy-live-monitor.yml` by `2396cc33aced` ("Recommended portfolio 2026-12-24 21:52 UTC
[skip ci]"); `477486235a33` only changed `runs-on` from `[self-hosted, gx10]` to `ubuntu-latest`.
Either way the credential name the step reads is the one that does not exist.

## Where the credentials actually come from (convention across the repo)

Searched `.github/workflows/*.yml`, `tools/`, `docs/` for how other 50webs deploys get DB credentials:

| workflow | secret(s) read | mechanism |
|---|---|---|
| `db-sync-to-mirror.yml:340` | `FINDTORONTOEVENTS_DB_CREDENTIALS` | JSON map `{db: [user, password]}` → `tools/db_mirror_export.py:631-671` (e.g. `ejaguiar1_stocks`, `ejaguiar1_sportsbet`). Runs 51099469547 / 51102860392 exported 7-8 DBs using this map. |
| `db-sync-bidirectional.yml:58` | `FINDTORONTOEVENTS_DB_CREDENTIALS` | same map, read as `creds['ejaguiar1_*'][1]`; run 51664264024 succeeded. |
| `deploy-fc-api-hotfix.yml:29` | `FINDTORONTOEVENTS_DB_CREDENTIALS` (fallback `DB_PASSWORD`) | writes the 50webs `favcreators/.env`; run 51720931836 log: `50webs: Using credentials from FINDTORONTOEVENTS_DB_CREDENTIALS`. |
| `db-scan` workflows (93 files) | `DB_PASS_STOCKS \|\| MYSQL_PASSWORD` (+ `DB_STOCKS_PASSWORD`) | stocks password; `tools/db_env.py:112-121` is the canonical reader. |
| `sports-clv-closing-capture.yml:87` | `SPORTS_DB_PASS` | `live-monitor/sports_clv_writer.py:281` (`DB_ENV = {"password": "SPORTS_DB_PASS"}`), connects to `mysql.50webs.com` as `ejaguiar1_sportsbet`; run 51722906131 freshness step: `SPORTS_DB_PASS: ***`, `"rows": 2`, `"verdict": "fresh"`. |
| `live-monitor/api/db_config.php` (committed source) | reads `/live-monitor/api/.env` keys `DB_STOCKS_PASSWORD`, `DB_SPORTS_PASSWORD` via `_lm_cred()` (`db_config.php:33-47, 71`), plus `ADMIN_API_KEY` | the FTP-deployed `.env` is the server-side store (`live-monitor/api/.env.example`); `.env` is 403 on live. |

So on the 50webs side: `ejaguiar1_stocks` = `FINDTORONTOEVENTS_DB_CREDENTIALS["ejaguiar1_stocks"][1]` /
`DB_PASS_STOCKS` (+ aliases `MYSQL_PASSWORD`, `DB_STOCKS_PASSWORD`), and
`ejaguiar1_sportsbet` = `FINDTORONTOEVENTS_DB_CREDENTIALS["ejaguiar1_sportsbet"][1]` / `SPORTS_DB_PASS`.
The site is live and serving: `https://findtorontoevents.ca/live-monitor/api/goldmine_tracker.php?action=dashboard`
→ 200 JSON `{"ok":true,...}`, `spike_scanner.php?action=status` → 200 `{"ok":true,...}`,
`goldmine_maintenance.php?action=status` → 200, `pair_fingerprint.php?action=status` → 200,
`sports_picks.php?action=today` → 200 `{"ok":true,...}`, `sports_odds.php?action=sports` → 200.
So the 50webs live-monitor deploy is NOT dead and the step must stay.

## What changed

`.github/workflows/torontoevent-deploy-live-monitor.yml`, step
"Deploy live-monitor/api/ to findtorontoevents.ca (50webs)":

- Env now passes the 50webs credential secrets that exist:
  `DB_CREDENTIALS_JSON: ${{ secrets.FINDTORONTOEVENTS_DB_CREDENTIALS }}`,
  `DB_PASSWORDS_JSON: ${{ secrets.DB_PASSWORDS_JSON }}` (kept as optional legacy),
  `DB_PASS_STOCKS: ${{ secrets.DB_PASS_STOCKS || secrets.MYSQL_PASSWORD || secrets.DB_STOCKS_PASSWORD }}`,
  `SPORTS_DB_PASS: ${{ secrets.SPORTS_DB_PASS }}`.
- The python heredoc resolves each password in this order:
  1. `DB_PASSWORDS_JSON` flat map `{db: password}` (the old format, if the secret ever exists);
  2. `FINDTORONTOEVENTS_DB_CREDENTIALS` map `{ejaguiar1_<db>: [user, password]}` (or plain string);
  3. per-database secret `DB_PASS_STOCKS` (stocks) / `SPORTS_DB_PASS` (sportsbet).
- Malformed JSON is a `::warning` and falls through to the next source instead of crashing.
- Missing stocks or sportsbet password now prints a clear `::error title=50webs ... DB password missing`
  naming the secret to set and exits 1 **before** overwriting `live-monitor/api/db_config.php` —
  instead of writing an unusable config or dying with a raw `JSONDecodeError`.
- Password values are escaped for PHP single-quoted strings (`\` then `'`).
- No secret value is printed; the step prints only `stocks=yes/MISSING sportsbet=yes/MISSING`.

No other step, trigger, timeout or secret was changed.

Added regression test: `tests/test_live_monitor_50webs_db_config.py` (10 tests) executes the workflow's
own embedded python block (extracted from YAML, run in a temp dir with dummy env values) and pins:
map-only, per-secret-only, legacy flat JSON, malformed JSON fallback, three missing-credential cases
(fail loud, no `Traceback`/`JSONDecodeError`, no file written), PHP quote escaping, and the env
secret names.

## Verification

Commands run after the last edit:

- `actionlint -shellcheck= .github/workflows/torontoevent-deploy-live-monitor.yml` → **rc 0**, no output
  (actionlint 1.7.12).
- `python -m pytest -q tests/test_workflow_lint_gate.py tests/test_served_php_no_db_password.py
  tests/test_php52_compat_lint.py tests/test_ftp_deploys_on_hosted_runners.py
  tests/test_scan_credentials_password_assignments.py` → **58 passed, 4 skipped** (skips are the 4 PHP runtime tests: no php binary on PATH).
- `python -m pytest -q tests/test_live_monitor_50webs_db_config.py` → **10 passed**.
- Local heredoc execution with dummy env values (`DB_CREDENTIALS_JSON` map only, `DB_PASSWORDS_JSON` flat
  only, per-DB secrets only, nothing set, quote-escaping case, malformed JSON case) → all 6 behaved as
  expected; dummy-only config written for the success cases and nothing written for the empty case.
- Live endpoint checks from this workstation (plain https):
  `goldmine_tracker.php?action=dashboard` → 200, `spike_scanner.php?action=status` → 200,
  `goldmine_maintenance.php?action=status` → 200, `pair_fingerprint.php?action=status` → 200,
  `sports_picks.php?action=today` → 200, `sports_odds.php?action=sports` → 200, `/live-monitor/` → 200,
  `/live-monitor/api/.env` → 403.

Not run locally: an actual Actions run of the modified workflow (requires the PR to merge and a push
touching `live-monitor/**` or the workflow). The next run after merge is the confirmation.
