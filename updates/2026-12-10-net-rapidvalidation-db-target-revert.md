# #2031 changed the .net endpoint's database and emptied it — live-measured, now reverted

**Date:** 2026-12-10

## What the live endpoints said

| host | before #2031 | after #2031 |
|---|---|---|
| `torontoevent.net` | `ok:true db:connected signals:{total:12149}` | **`ok:true db:connected signals:{total:0} last_updated:null`** |
| `findtorontoevents.ca` | `ok:true db:connected signals:{total:35426}` | unchanged — 35,426 |

The `.net` endpoint kept reporting **ok:true and db:connected** while serving an empty dataset. A green endpoint that answers with zeros is the
exact false-success shape this audit exists to remove, and no annotation, gate or freshness check catches it: `last_updated:null` is the only
tell, and the workflow's own check only fails on the string `Never`.

## Why

#2031 replaced the pinned `localhost` / `ejaguiar1_stocks` with `getenv('TORONTOEVENT_DB_HOST')` / `getenv('TORONTOEVENT_DB_NAME')` fed
from repository secrets. Those secrets point at `mysql.50webs.com` + `ejaguiar1_events`. Verified directly:

```
ejaguiar1_events  tables matching rapid*: []            -> nothing to serve
ejaguiar1_stocks  rapid_signals = 35,426 rows, MAX(created_at) = 2026-11-20 19:49:19
```

So the new target authenticates fine and has no rapid_validation tables at all. Note also that `os.environ.get(key, default)` does not fall
back when the secret is **missing**: GitHub sets the variable to an empty string, so the "fallback" never applies and `DB_HOST` would be `''`.

## What this does

Pins `DB_HOST='localhost'` and `DB_NAME='ejaguiar1_stocks'` back — the only target that has ever served this endpoint's data — and drops the
two now-unused secret mappings. `TORONTOEVENT_DB_USER` / `TORONTOEVENT_DB_PASS` are untouched, and #2031's placeholder guard is kept.

## Verification

- Generator executed with `TORONTOEVENT_DB_HOST=mysql.50webs.com` and `TORONTOEVENT_DB_NAME=ejaguiar1_events` in the environment; the
  emitted `db_config.php` contained `DB_HOST='localhost'` and `DB_NAME='ejaguiar1_stocks'`, i.e. the secrets no longer decide the target.
- Workflow YAML parses; one job.
- Live confirmation is the next dispatch: `.net` must return `signals.total = 12149` again.

## Correction to my earlier review of #2031

I blocked that PR on the basis of its *description* ("point the endpoint at mysql.50webs.com/ejaguiar1_events"), predicting an empty schema.
The code as written did something subtler — it made the target a secret — and it was merged. The outcome I predicted still happened; the
mechanism was not the one I named. Recording that so the review trail is accurate.
