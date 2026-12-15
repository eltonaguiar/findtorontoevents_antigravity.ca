# db_sync.py: read passwords from environment only

Date: 2026-12-15

## What changed

- Removed all hardcoded password strings from `db_sync.py`.
- `SOURCE_DATABASES` now reads each DB password with `_db_password()`.
- `GODADDY_PASS` no longer has a literal default.
- The existing `FTPGODADDYPASS` env lookups stay in place.

## Environment variables

Set these before running `db_sync.py`:

| Database | Primary env var | Fallback env vars |
|---|---|---|
| `ejaguiar1_events` | `DB_PASS_EVENTS` | `DB_PASS_EJAGUIAR1_EVENTS` |
| `ejaguiar1_memecoin` | `MEMECOIN_DB_PASS` | `DB_PASS_MEMECOIN`, `DB_PASS_EJAGUIAR1_MEMECOIN` |
| `ejaguiar1_stocks` | `DB_PASS_STOCKS` | `DB_PASS_EJAGUIAR1_STOCKS` |
| `ejaguiar1_sportsbet` | `DB_PASS_SPORTSBET` | `DB_PASS_EJAGUIAR1_SPORTSBET` |
| `ejaguiar1_tvmoviestrailers` | `DB_PASS_TVMOVIESTRAILERS` | `DB_PASS_EJAGUIAR1_TVMOVIESTRAILERS` |
| `ejaguiar1_favcreators` | `DB_PASS_FAVCREATORS` | `DB_PASS_EJAGUIAR1_FAVCREATORS` |
| `ejaguiar1_deals` | `DB_PASS_DEALS` | `DB_PASS_EJAGUIAR1_DEALS` |
| `ejaguiar1_news` | `DB_PASS_NEWS` | `DB_PASS_EJAGUIAR1_NEWS` |
| GoDaddy mirror | `DB_PASS_SERVER_FAVCREATORS` | none |
| Source/offsite FTP | `FTPGODADDYPASS` | none |

If a source DB password is empty, the direct MySQL step is skipped and the
existing PHP export fallback runs.

## GitHub Actions

No workflow currently calls `db_sync.py`. If a workflow starts to call it, map
repository secrets to these env vars in the workflow. Do not put real values
in code, docs, commits, or the Google Sheet.

## Security note

Old passwords are still in git history and in the closed PR #2385 branch.
Rotate all exposed DB passwords. Rewrite history only with owner approval.
