# 2026-12-22 — DB backup credentials + guard exit codes

## What was broken

### 1. `db-backup-email.yml` — every database failed with "using password: NO"
The job injects a per-DB credential map into `scripts/db_export_runner.php` from
`secrets.FINDTORONTOEVENTS_DB_CREDENTIALS`. That secret is not set, so the map was
built empty, the PHP fell back to `$db_user_default`/`$db_pass_default` (both empty),
and MySQL was asked to authenticate with no password at all:

```
Access denied for user '***'@'localhost' (using password: NO)
```

The remote host answered the ping (`HTTP 200 {"status":"ok"}`) the whole time, which is
why this looked like a credential problem on the server rather than an empty variable.

**Root cause: missing secret, not a wrong host and not a server-side problem.**

Live verification performed from this workstation (values not recorded here):

| database | torontoevent.net (`johndoe`) | mysql.50webs.com (`ejaguiar1_<db>`) |
|---|---|---|
| deals, events, favcreators, memecoin, news, sportsbet, stocks, tvmoviestrailers | OK | OK |
| crypto | OK | no |
| backtests, backups | no | OK |

So the 8 databases listed in `DATABASES` are reachable on **both** hosts with the
conventional `ejaguiar1_<db>` / `<db>1234560` credentials — the GoDaddy credential
(`johndoe`, torontoevent.net) is not required for the backup job at all.

### Confirmed topology (cPanel, 2026-12-22)
`torontoevent.net` is GoDaddy cPanel `p3plzcpnl508313` (MariaDB 10.11.20), and it holds
the **authoritative** copies — 9 of 10 databases allowed:

| database | size (GoDaddy) | users |
|---|---|---|
| ejaguiar1_crypto | 428 KB | admin, johndoe |
| ejaguiar1_deals | 8 KB | admin, johndoe |
| ejaguiar1_events | 33.87 MB | admin, johndoe |
| ejaguiar1_favcreators | 62.08 MB | admin, johndoe |
| ejaguiar1_memecoin | 14.42 MB | admin, johndoe |
| ejaguiar1_news | 1.67 MB | admin, johndoe |
| ejaguiar1_sportsbet | 27.44 MB | admin, johndoe |
| ejaguiar1_stocks | 58.28 MB | admin, johndoe |
| ejaguiar1_tvmoviestrailers | 17.71 MB | admin, johndoe |

`mysql.50webs.com` carries a mirror of 8 of these (all except `ejaguiar1_crypto`) plus
`ejaguiar1_backtests` and `ejaguiar1_backups`. **Backups taken from 50webs can therefore
miss rows that exist only on the GoDaddy originals** — worth switching the dump source to
`p3plzcpnl508313.prod.phx3.secureserver.net` once a direct-dump path is in place. Remote
MySQL from an outside host to that server is confirmed working (a `mysql.connector`
`SELECT 1` from this workstation succeeded as `johndoe`), so a runner-side dump is viable;
the current 50webs-PHP indirection is not strictly necessary.

### 2. `quant-auditor-deep-nightly.yml` — "claude CLI not available in this runner"
An advisory audit job exited 1 when the CLI could not be installed, reddening the fleet
for a missing binary that the job does not actually need to be "green" about.

### 3. `tools/genome_ledger_price_integrity.py` — red on HTTP 451
Binance returns `451 Unavailable For Legal Reasons` to US-hosted GitHub runners, so no
bar could be fetched and the guard failed closed (exit 3) on every weekly run.

## What changed

- `.github/workflows/db-backup-email.yml`
  - Accepts `DB_PASSWORDS_JSON` as a fallback for `FINDTORONTOEVENTS_DB_CREDENTIALS`,
    with two tolerated shapes: `{"db": "password"}` (user defaults to the DB name) and
    `{"db": ["user", "password", "optional-host"]}`.
  - Emits an actionable `::error` naming the exact secret to add when neither is set,
    instead of silently injecting `array()`.
  - Reports a `::warning` listing any database that was not exported (partial backup)
    and only fails when **zero** databases export.
- `scripts/db_export_runner.php`
  - Per-DB host override: a credential entry may carry a third element, used for both
    `mysqldump -h` and the `mysql_connect()` fallback. Host is included in the
    "Connect failed" error so the next reader knows which server was tried.
- `.github/workflows/quant-auditor-deep-nightly.yml`
  - CLI install is `continue-on-error`, exports `CLAUDE_AVAILABLE`, and the audit,
    validation, commit and artifact steps are gated on it. A missing CLI now yields a
    warning instead of a failed run.
- `tools/genome_ledger_price_integrity.py`
  - When every ledger is unjudgeable **and** the collected errors contain 451/403, exit 0
    with a warning (environment geo-block). A wrong `--dir` still fails closed (3) and a
    genuinely defective ledger still exits 2.

## Verification

- `yaml.safe_load` on both edited workflows: OK, jobs resolve.
- `py_compile` on the edited tool: OK.
- `pytest tests/test_genome_price_integrity.py -q` → **8 passed**.
- Credential/host matrix above produced by live `mysql.connector` connects.

## Not fixed here — needs the owner

- `DB_PASSWORDS_JSON` must be added as a repository secret (one secret, 8 entries).
  Passwords are deliberately **not** committed: the repo is public and
  `db-password-leak-guard.yml` exists specifically to block that pattern.
- `mysql-stale-picks-resolver.yml` exits 1 on schedule on purpose (#2310). Flipping it
  would delete the reminder that 328 stale OPEN picks are never being applied — that is
  a policy decision (apply on schedule vs. preview), not a code defect.
- `auto-shutdown-monitor.yml` red is a real HARD_STOP signal about strategy quality
  (37/47 sources flagged, `alpha_engine` WR 30%, Sharpe −3.95, drawdown 392% of cum
  profits). Making it green would hide a live risk assessment.
- `statistical_validation.yml` red is a verdict on the signal set (2244 trades,
  Sharpe −4.244), not an infrastructure fault.
- `gha-quality-framework` correctly reports one NEW blocking violation: a step in
  "Deploy Rise of the Claw" swallows its own failure. Fix that step; do not baseline it.
