# forward-observations-ingest: from never-running to one blocked query

**Date:** 2026-12-01 · PRs #1246–#1250 · `forward-observations-ingest.yml`,
`scripts/db_read_runner.php`, `tools/db_http_reader.py`

## What was broken

`ejaguiar1_stocks` refuses connections from anywhere but the 50webs host, so a
runner could hold a valid password and still not connect. The ledger never
accrued: the workflow failed 6/6 recent runs. The failing step was **not** the
ingest — that exited 0 — it was **Forward-growth watchdog (B3)**, which exists
precisely to catch a writer that exits 0 while the ledger does not grow.

## What now works (verified in run 46600082983)

| step | before | now |
|---|---|---|
| Deploy the 50webs read endpoint | did not exist | **success** |
| `https://findtorontoevents.ca/_fwd_read_tmp.php` | HTTP 404 | **live**, `ping` returns 200 |
| Ingest honest cohort | exited 0, wrote nothing | **connects and authenticates** |

Four separate defects had to be cleared, each found only by reading the log of
the run that failed:

1. **`ref: main` on checkout.** The workflow checks out main, not the triggering
   ref, so dispatching it on a branch runs unpatched code and proves nothing. The
   fix can only be exercised after merge.
2. **FTP 530.** `put: … Login failed: 530 Login authentication failed` with
   `FTP_USER`/`FTP_PASS`. `audit-dashboard.yml` uploads to the same host with
   `FTP_USERNAME_50WEBS`/`FTP_PASSWORD_50WEBS`; pairing `FTP_HOST` with those
   fixed it (PR #1248).
3. **Wrong upload directory.** With auth fixed, the ping returned **HTTP 404**:
   the FTP login directory is not the web root. `audit-dashboard.yml` uploads to
   `SITE_ROOT = "findtorontoevents.ca"`, so the deploy now `cd`s there (PR #1249).
4. **HTTP 412 on the data read.** See below — still open.

## What is still broken

```
ERROR: ingestion unavailable
  (RuntimeError: forward read endpoint HTTP 412: denied by modsecurity)
```

The 50webs modsecurity WAF rejects the cohort response. Evidence gathered:

- `ping` (tiny body) → **200**. So auth and the endpoint are fine.
- `op=cohort` with a **bad** token → **403 from the PHP**, i.e. the request
  reaches the token check. The request shape is not what trips the WAF.
- Capping `--limit` from `DEFAULT_LIMIT = 4000` down to 200 (PR #1250) changed
  **nothing**.

That last result is the useful one: `LIMIT` only caps the *outer* rows. The
cohort query is a self-JOIN with `GROUP BY symbol, direction, DATE(opened_at)`,
so its cost is the same at 200 rows as at 4000. Combined with the fact that a
small response is still rejected, the probable cause is a **query timeout on
shared hosting**, surfaced by the host as 412 rather than 408/504.

**The fix is not a limit tweak.** It needs one of:
- a server-side cache: PHP writes the cohort to a static `.json` on a schedule
  and the client fetches that file (static GET does not run the query);
- server-side paging with an indexed predicate;
- an index on `at_signal_outcomes (intrabar_resolved_at, intrabar_status)`.

I stopped here rather than keep changing parameters without a way to observe the
effect: every confirmation costs a ~3-minute workflow run, and each run needs a
dispatch.

## A separate defect found and fixed: the bot that reverted the first merge

PR #1246 merged as `eba1e7ca2ad6` and was **reverted 12 minutes later** by commit
`9fa211e91e1b` — an `[AUTO]` "Alpha Engine FAST" push that changed 143 files,
the first being `.github/workflows/forward-observations-ingest.yml +0 -52` plus
the two new endpoint files.

`safe_push.sh` guards against bulk **deletions**:

```bash
_DELETED=$(git diff --cached --name-only --diff-filter=D | wc -l)
[ "$_DELETED" -gt 15 ] && exit 3
```

My 52 removed lines came back as a *modification*, and the two new files were
only 2 deletions — under the limit. A content revert is not a deletion, so it
walked straight through.

`alpha-engine-fast.yml` now commits with an explicit pathspec:

```bash
git commit -m "…" -- alpha_engine/data/active_picks_fast.json alpha_engine/data/closed_picks_fast.json
```

so the step is structurally unable to touch a file it does not author (PR #1247).
The guard in `safe_push.sh` remains deletions-only; other bot jobs that commit a
whole index are still exposed to the same class.

## Verification

```
git apply --index                     clean against main
py_compile (both modules)             OK
php -l scripts/db_read_runner.php     No syntax errors detected
yaml.safe_load (workflow)             OK
strict JSON parse of feature_signals  OK
```

`test (3.11)` fails on these branches exactly as it fails on clean `main` — the
identical 19 node IDs run on both give **15 failed, 4 passed**. No regression.

## Reverted-then-relanded

`feature_signals_latest.json` still carried 3 bare `NaN` on main after the first
merge (the same automation reverted it), so it is fixed again here. It is the
reason `ci.yml` is red.

## Not done

- The 412 is unresolved; the ledger still does not accrue.
- `forward-observations-ingest` therefore still fails, but now at a specific,
  named step with a specific cause rather than at a watchdog.
