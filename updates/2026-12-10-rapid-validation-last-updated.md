# Status endpoint never returned `last_updated`, so a healthy engine still failed the freshness check

**Date:** 2026-12-10

## Symptom

After #2002 and #2006 deployed, the endpoint finally answered honestly:

```
HTTP/1.1 200 OK
{"ok":true,"db":"connected","initialized":true,
 "rankings":{"promoted":12,"testing":18,"eliminated":16},
 "signals":{"total":12149,"closed":12149},"timestamp":"2026-12-10 12:09:10"}
```

…and the workflow still failed:

```
Initialized: True
Last updated: Never
Promoted: 12   Testing: 18   Eliminated: 16
##[error]the engine has never recorded an update (last_updated=Never)
```

## Why

The check reads `d.get('last_updated', 'Never')`. The status action never emitted that key. It emitted `timestamp`, which is
*when the status was rendered* — not when the engine last wrote anything. So the check could not tell a live engine from a
dead one, and failed a healthy one.

## Fix

The status branch now derives the field from the database, and only from the database:

```php
$last_updated = null;
$lu = mysqli_query($conn, "SELECT MAX(last_updated) AS lu FROM rapid_strategy_stats");
// …fallback: SELECT MAX(created_at) AS lu FROM rapid_signals
'enabled' payload: 'last_updated' => $last_updated,
```

**Deliberately not `date('now')`.** Stamping the current time would have turned this gate green while an idle engine still
looked fresh — a false success of exactly the kind this audit exists to remove. If the DB has no rows, the field stays
`null` and the check fails, correctly.

## Verification

- `php -l` clean on the file.
- Executed `?action=status` under a PHP 8.3.37 **without** mysqli: still returns parseable JSON
  (`{"ok":false,"error":"mysqli extension unavailable on this host","db":"unavailable"}`), so the new queries cannot
  reintroduce the empty-500 failure mode on a host lacking the extension.
- The DB-backed branch can only be proven on the live host (which does have mysqli, as `db:"connected"` now shows); that
  verification is the next dispatch of `torontoevent-rapid-validation.yml`.

## Note on the numbers

`signals.total == signals.closed == 12149` — the engine has no open signals at all. That is worth a separate look; it is not
something this change should paper over.
