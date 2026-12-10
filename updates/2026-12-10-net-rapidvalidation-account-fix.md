# .net rapid-validation: the account was the events user — repointed at the stocks account

**Date:** 2026-12-10 — follows #2037 (which pinned host/name and made it worse).

## Live sequence, measured

| time | deploy | endpoint |
|---|---|---|
| 13:00 | pre-#2031 code | `ok:true db:connected signals.total=12,149` |
| 13:12 | #2031 (`user=ejaguiar1_events`, `db=ejaguiar1_events`) | `ok:true db:connected signals.total=0` |
| 13:58 | #2037 (pinned host/name, **kept** user/pass secrets) | `ok:false` — `Access denied for user 'ejaguiar1_events'@'localhost'` |

#2037 read the symptom ("empty schema") and fixed the wrong half. The `TORONTOEVENT_DB_*` secrets were **created at 13:12:01–13:12:03 by the
#2031 merge itself** — all four point at the events database. Pinning `DB_NAME` to `ejaguiar1_stocks` while leaving `DB_USER` as
`ejaguiar1_events` produced a guaranteed denial, which is exactly what the run at 13:58 reported.

## What changed

- `DB_USER` is pinned to **`ejaguiar1_stocks`** (the account that owns the database the endpoint serves).
- `DB_PASS` now comes from `DB_PASS_STOCKS` (falling back to `DB_STOCKS_PASSWORD`) — the fleet's stocks password, rotated
  2026-12-10T13:48 — instead of `TORONTOEVENT_DB_PASS`, which holds the events password.
- The placeholder guard still refuses to deploy an unauthenticated config.

Verified locally by running the generator with `DB_PASS_STOCKS=TESTPASS`: it emits `DB_HOST='localhost'`, `DB_USER='ejaguiar1_stocks'`,
`DB_PASS='TESTPASS'`, `DB_NAME='ejaguiar1_stocks'`. YAML parses, one job.

## What this cannot prove

The password itself. GoDaddy grants MySQL by **source host** — connecting from this machine to `132.148.176.163:3306` returns
`Access denied for user ... @'142.181.219.3'` for *every* user/password combination tried, including ones known valid elsewhere, because the
grant is host-scoped rather than credential-scoped. So the only way to know is the run itself, from inside the hosting account.

If this run still reports access denied, the remaining unknown is the password for `ejaguiar1_stocks@localhost` on that server, and the next
step is to read it from cPanel rather than guess again.

## Lesson

Twice in a row I fixed the part of the config I could see and left the part the same secrets fed. A generated credentials file has four
fields; three of them came from one secret set created by the same commit that broke the endpoint.
