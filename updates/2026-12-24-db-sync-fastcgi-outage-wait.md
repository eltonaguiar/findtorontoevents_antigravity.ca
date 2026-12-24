# db-sync: wait out the .ca FastCGI outage instead of failing after 30 s

Date: 2026-12-24
Workflow: `.github/workflows/db-sync-bidirectional.yml`
Tests: `tests/test_db_sync_fastcgi_outage_wait.py`, `tests/test_db_sync_apply_errors_gate.py`

## What was broken

`findtorontoevents.ca` (vhost on the 50webs account, `162.210.101.36`) drops its
FastCGI process pool for minutes at a time. While it is down, **every** php
script on that vhost answers HTTP 500 with Apache's

```
Error message: mod_fcgid: error reading data from FastCGI server
```

or a 999-byte `503 Service unavailable!`. Static files and the SPA fallback keep
answering normally, so the host looks up.

Two consequences for the sync:

1. **Direction A→B fails after the data has already landed.** `db_sync_export`
   and `db_sync_apply` succeed, then `db_sync_mark` hits the window and the whole
   leg fails. The re-export happens next run, so the work is not lost — the run
   is just red for a host reason nobody can act on.
2. **The retry budget was far too small.** Export, apply and mark each did
   `for attempt in range(3): ... time.sleep(10)` — 20 s of sleeping, 30 s of wall
   time. Measured windows lasted 30–300 s.

Runs that died this way (all after a successful apply):

| run | symptom |
| --- | --- |
| `51641805744` | export page answered `500` at offset 0 for the whole window |
| `51642898411` | `Applied 311`, then `Mark-synced failed: HTTP Error 500` |
| `51647170410` | refused the export at offset 0 after three `500`s |

`51649479277` (19:06 UTC) was green because it happened to run between windows.

## Measured 2026-12-24 (UTC)

Five outage windows, each self-clearing with nobody intervening:

`18:16–18:20`, `18:27–18:30`, `18:38–18:41`, `18:45:40–18:46:11`, `18:51:02–18:51:23`.

Live reproduction from a workstation (19:22–19:26):

```
findtorontoevents.ca/fc/api/ping.php   -> 500, 1035-byte mod_fcgid body
                                        -> 503, 999-byte "Service unavailable!" under 10-way load
findtorontoevents.ca/fc/api/bogus_xyz_9f2.php -> 200 (SPA HTML) during the same window
findtorontoevents.ca/                  -> 301
tdotevent.ca/fc/api/ping.php           -> 200 {"ok":true,...,"php_version":"5.2.17"}
torontoevent.net/fc/api/ping.php       -> 200 (different host 132.148.176.163, PHP 8.3.38)
```

So it is the `.ca` vhost's php handler, not the account, not the network, and
not the sync scripts. The two directions share those hosts, so both need the same
patience.

## What changed

Both `<<'PYEOF'` steps in `db-sync-bidirectional.yml` now route every request
through one helper, `call_json(url, what, data=None, headers=None, outage=None)`:

- **Waits on the handler only.** `is_host_outage()` is true for an `OSError`
  (reset, timeout, refused) and for any HTTP `5xx`. Every sync script reports its
  own failure as HTTP 200 JSON (`{"status": "partial", "errors": n}`), so a 5xx
  can only be the handler — mod_fcgid refusing to spawn php, or the pool dying
  mid-request with no Apache error page attached. A `4xx` (404 after a bad
  deploy, 403 on a token) fails on the first response: waiting cannot fix it.
- **Backoff `10, 20, 30, 60, 120, 180, 180` s**, capped at `OUTAGE_BUDGET_SECONDS
  = 900` per step. The budget lives in one `OutageWait` object per direction, so
  page 2 does not restart the clock — pages × 600 s would blow the job's own
  `timeout-minutes: 30`.
- **Empty bodies are not outages.** A `200` with no body, or half a JSON
  document, means php ran and died before printing — the 128 MB `memory_limit`
  mode that PR #2651 already bounded. It gets two 10 s retries and then a
  `SystemExit` naming `memory_limit`, instead of burning 15 minutes of patience.
- **Exhausting the budget still fails loudly.** The message is `"<what>: <error>
  after N attempt(s) and Ms of waiting -- the host is not serving php; refusing to
  report it as nothing to sync"`, preserving PR #2651's rule that an unreachable
  host is never reported as "0 entries".
- `unanswered_chunks` is gone from both directions. A chunk that never answers
  raises inside `call_json`, so it cannot be counted as a clean chunk; the
  direction's `sync_failures` tuple is now `(dbname, total_errors, error_details)`
  and the report loops print one `::error` for the errored-entry count.

`Ensure sync tables on both sites` is unchanged: it is already non-fatal
(`::warning`), and it runs before any data is read, so a window there costs
nothing but a warning.

## How it was verified

1. **Both heredocs compile**: extracted from the parsed YAML, dedented, and
   `py_compile`d — 262 and 257 lines.
2. **`yaml.safe_load`** parses the workflow; `actionlint` clean.
3. **`tests/test_db_sync_fastcgi_outage_wait.py`** (13 tests) executes the
   workflow's own helper block against a stubbed `urllib.request.urlopen` with
   `time.sleep` recorded:
   - three `mod_fcgid` 500s then a good page → the page is returned, after
     `[10, 20, 30]` s of sleeping;
   - a 300 s window (five 500s) succeeds, where the old 3×10 s retry died at 30 s;
   - a bare 500 with no Apache body is still the handler → retried;
   - 503, and a `URLError` reset → retried;
   - a 404 → `SystemExit` on the **first** call, zero sleeps;
   - a 403 token error → immediate failure;
   - an empty body → `SystemExit` naming `memory_limit` after exactly two 10 s
     retries (not the 900 s budget);
   - a half-JSON body → same treatment;
   - a permanently down host → `SystemExit`, total wait inside the budget and at
     least half of it used;
   - one `OutageWait` across two urls → the second waits strictly less than the
     first and the total stays inside 900 s;
   - both directions carry the new policy and neither retains a `range(3)` retry.
4. **`tests/test_db_sync_apply_errors_gate.py`** — the existing suite that
   executes both directions end to end — still passes, with its
   "chunk that never answers" case updated from the removed
   `::error title=db-sync apply unanswered::` line to the new message.
5. **The four sibling suites** (`export_budget`, `import_failfast`,
   `verify_retry`, `ftp_credential_pairing`) still pass: `32 passed`.
6. Combined run of the two sync suites: `19 passed`.
7. Worst case wall time after the change: 900 s of waiting + normal sync work,
   inside the job's `timeout-minutes: 30`. Before the change the worst case was
   ~30 s and it failed every time the window outlasted it.

Not verified: an actual outage during a live run. The next scheduled run
(`41 8 * * *`) or a `workflow_dispatch` is the first real observation.

## Related

- PR #2651 (`19048d8b61b2`) bounded the export payload and made an unanswered
  page fatal; this change keeps that rule and adds the patience it needed.
- The host-side ask (a ticket to 50webs about the FastCGI pool) is drafted but
  not sent — external communication needs explicit approval.
