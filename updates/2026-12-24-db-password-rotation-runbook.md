# DB password rotation — coordinated runbook (2026-12-24)

Card: `Home-84`. Nothing here is done yet; this is the exact order so the rotation does not
turn into an outage. No password value appears in this file, and none should be added.

## Why it is a coordinated change, not ten `ALTER USER`s

- The published `<service>1234560` family still authenticates for **10 of 10** `ejaguiar1_*`
  accounts (`backtests`, `backups`, `deals`, `events`, `favcreators`, `memecoin`, `news`,
  `sportsbet`, `stocks`, `tvmoviestrailers`), each granted to host `%`, so
  `mysql.50webs.com` accepts them from any IP. `ejaguiar1_movieshows` and
  `ejaguiar1_debuglog` reject it — those two values are already dead.
- The account cannot rotate itself: `GRANT USAGE ON *.*` plus db-scoped `ALL`, no
  `CREATE USER` / `ALTER USER` (errno 1142 on `mysql.user`). **The only route is the
  50webs control panel → Databases**, one user at a time.
- A new MySQL password does not reach the code by itself. Three delivery paths exist and all
  three must be updated in the same window:
  1. **GitHub Actions secrets** — the jobs pass them into the scripts, and
     `db-sync-to-mirror.yml` *renders them into a deployed PHP file* by replacing
     `DB_PASS_PLACEHOLDER` and appending the `SYNC_DB_CRED_MAP` array.
  2. **Files on the servers** — `favcreators/docs/api/.env` (and `.env.events`), read by
     `db_config.php`, which prefers the **file over** `getenv('MYSQL_PASSWORD')` for that key.
     A stale `.env` therefore wins over a correct secret.
  3. **`DB_SCRIPT_TOKEN`**, which is also `FC_DIAG_TOKEN` inside `db_test.php`,
     `debug_paths.php` and `diag_list_state.php` (`getenv` first, then the sibling `.env`).
     Rotating it breaks the deploy workflow's own verification probe until the hosts agree.

## Blast radius (measured with `git grep` over `.github/workflows` on `main`)

| secret | references | what it drives |
|---|---|---|
| `MYSQL_PASSWORD` | 164 | favcreators DB, the sync scripts, most PHP deploys |
| `DB_PASS_STOCKS` | 129 | `ejaguiar1_stocks` — the largest consumer |
| `DB_PASSWORDS_JSON` | 25 | multi-database jobs (crypto/deals/events) |
| `DB_SCRIPT_TOKEN` | 21 | `X-Diag-Token` gate on the three diag endpoints + sync-script auth |
| `DB_STOCKS_PASSWORD` | 19 | stocks (older name, same database) |
| `AUDIT_DB_PASS` | 17 | `/audit` dashboard payload |
| `DB_PASS_BACKTESTS` / `DB_BACKTESTS_PASSWORD` / `BACKTESTS_DB_PASS` | 10 / 4 / 4 | `ejaguiar1_backtests` — three names for one password |
| `TORONTOEVENT_DB_PASS` | 7 | the GoDaddy mirror (`torontoevent.net`) |
| `FINDTORONTOEVENTS_DB_CREDENTIALS` | 3 | whole credentials JSON, used by `db-sync-bidirectional.yml` |

Server-side readers: `favcreators/docs/api/db_config.php` → `.env` → `getenv` → `DB_PASS_SERVER_FAVCREATORS` /
`DB_PASSWORD` / `DATABASE_PASSWORD` fallbacks; plus `deployed_snapshot/…/db_connect2.php`,
`findforex2`, `findstocks`, `findcryptopairs`, `live-monitor` — all the same pattern.

## Order

Rotate **least blast radius first**, `favcreators` last, verifying after each one instead of
after all ten. Stop at the first failure: an unrotated database is recoverable, a half-migrated
one that every job now fails to reach is not.

| step | database user | verify before continuing |
|---|---|---|
| 0 | — | `DB_PASSWORD_CANDIDATES='[...]' python tools/probe_db_password_liveness.py` exits **1** today. Re-measured against `main` on 2026-12-24: **10 of 10** accounts still accept a published-family value — nine have their own literal committed in the repo's prose, and `sportsbet` accepts the `<service>1234560` pattern although no literal for it is committed, so a tree scan alone can never show this family dead. Record the number; it must reach 0 of 10. |
| 1 | `ejaguiar1_backups` | cron `58 6 * * *` (`db-sync-to-mirror`) still green on its next fire |
| 2 | `ejaguiar1_backtests` | `forward-observations-ingest` (`41 */6 * * *`) green |
| 3 | `ejaguiar1_news` | — |
| 4 | `ejaguiar1_deals` | — |
| 5 | `ejaguiar1_events` | `favcreators/…/.env.events` updated **on disk** on `.ca` and the mirror |
| 6 | `ejaguiar1_memecoin` | `findcryptopairs/api/meme_scanner.php` answers 200, not 500 |
| 7 | `ejaguiar1_sportsbet` | `live-monitor` endpoints 200 |
| 8 | `ejaguiar1_tvmoviestrailers` | `MOVIESHOWS2/3` endpoints 200 |
| 9 | `ejaguiar1_stocks` | `/audit` payload regenerates; `AUDIT_DB_PASS` + `DB_PASS_STOCKS` both updated |
| 10 | `ejaguiar1_favcreators` | the live sync: one `db-sync-bidirectional` dispatch with `dry_run=true`, and the `Diagnose synced user lists` step must still print `creators=118 bytes=156098 row_sv=901` |
| 11 | `DB_SCRIPT_TOKEN` → `FC_DIAG_TOKEN` | anonymous `diag_list_state.php` still answers **403**; with the **new** token it answers 200 |

Do the panel change and the secret change back-to-back — the interval is the outage window.
Keep a local, un-tracked copy of each old value until its replacement is verified, so a bad
rotation is one panel `ALTER` back rather than a rebuild.

## Propagation (the step people forget)

1. Panel: 50webs → Databases → set each user's password. There is no `ALTER USER` route.
2. Repo: `gh secret set <NAME> -R eltonaguiar/findtorontoevents_antigravity.ca` for every name
   in the table, **including the three aliases for `backtests`** and the
   `FINDTORONTOEVENTS_DB_CREDENTIALS` JSON (that one carries several of them at once).
3. Server files: update the deployed `.env` / `.env.events` on `findtorontoevents.ca`,
   `tdotevent.ca` and `torontoevent.net` (FTP is 530 from this workstation — use the
   `deploy-fc-api-hotfix` / `db-sync-to-mirror` workflows, which re-render the file).
4. Re-render: `gh workflow run db-sync-to-mirror.yml` (it writes `DB_PASS_PLACEHOLDER` into the
   deployed PHP) and `gh workflow run deploy-fc-api-hotfix.yml` (it writes `FC_DIAG_TOKEN`).
   `deploy-fc-api-hotfix` also runs on every push to `main`, so an unrelated merge propagates a
   stale token — that is why the token step belongs in the same window.
5. Registry: move `expiry` on the `DB_PASS_*` entry past today plus its `warn_days`, in the same
   commit as the verification. Setting `confirmed_at` alone does **not** clear the gate: `evaluate()`
   in `tools/check_secret_rotation.py` copies `confirmed_at` onto the row and never reads it again
   (status is `days_left < 0` → `expired`, `<= warn_days` → `due`, otherwise `ok`, and `days_left`
   comes from `expiry` alone), so the entry keeps reporting `expired` until `expiry` itself moves.
   Record `confirmed_at` as provenance for the next reader, not as the switch.

## Verification (all cheap, all off-server)

```bash
# 1. the published values must now FAIL everywhere
DB_PASSWORD_CANDIDATES='[...old values...]' python tools/probe_db_password_liveness.py   # expect exit 0, 0/10
# 2. the new values must work, from the same runner (not from this workstation)
gh workflow run db-sync-bidirectional.yml -f dry_run=true
gh run view <id> --log | grep -aE "user 2:|creators="
# 3. the diag gate still gates
curl -sS -o /dev/null -w '%{http_code}\n' https://findtorontoevents.ca/fc/api/diag_list_state.php?user_id=2   # 403
# 4. no literal came back into the tree
python tools/scan_credentials_git.py && python tools/check_literal_secrets.py --self-test
# 5. the registry no longer warns
python tools/check_secret_rotation.py
```

Space live probes ≥8 s apart and avoid bursts: Atomicorp answers `412 denied by modsecurity` and
GoDaddy returns a 200 `One moment, please...` challenge page, neither of which is a measurement.

## Rollback

Single database: set the previous value back in the panel `ALTER`-equivalent (Databases → user →
change password) and in the one secret that names it. Nothing else changes: the probe authenticates the ten
accounts individually, so each password belongs to exactly one user.

Whole window: re-set all ten to the previous values and re-dispatch `db-sync-to-mirror` +
`deploy-fc-api-hotfix`. The old values still authenticate until the panel change lands, so an
aborted window costs one deploy, not data.

## Out of scope, and why

- **Git history.** ~371k commits contain the values. A rewrite is the owner's call and is not
  required for the fix: after rotation the published strings authenticate nowhere.
- **Narrowing the `%` grant.** Every user is granted to `%`. If the panel allows a host
  restriction, `142.126.185.227` is *not* the right allowlist — GitHub Actions runners arrive from
  a changing pool (the report's own top-IP table shows several `3.41.*` / `48.*` addresses), so a
  host restriction trades a public-password problem for a random job failure.
