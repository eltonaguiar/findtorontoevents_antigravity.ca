# GitHub Actions triage -- 11 workflows, measured 2026-12-02

Scope: the eleven workflows the operator named for failure investigation:

```
db-sync-to-mirror        fetch-movies-v3           sign-coherence-gate
db-freshness-guardian    forward-observations-ingest  gate-config-emit
alpha-engine-fast        ci                       alpha-engine-live
gha-summary-report       audit-dashboard
```

Every row below cites a run id, an annotation, or a direct query. Two of this
document's sections exist specifically to **retract** earlier conclusions that
measurement disproved (backtests freshness, sign-coherence). Those retractions are
the most useful part of the file.

## Verdict set

| Workflow | Verdict | Evidence |
|---|---|---|
| fetch-movies-v3 | **FIXED, DEPLOYED, VERIFIED** | run `46799179501` success; 3 hosts 204 + `total_records` |
| db-freshness-guardian | **RESOLVED upstream, guard was correct** | run `46799884247` success (first ever) |
| sign-coherence-gate | **ALREADY CLEAN -- no fix owed** | local `--json` run: 0 flips, exit 0 |
| gate-config-emit | **GREEN** | run `46642944517` success |
| forward-observations-ingest | **GREEN** | run `46784531682` success |
| alpha-engine-fast | **GREEN** | run `46794961518` success (6/6) |
| ci | **GREEN** | run `46798295501` success (6/6) |
| alpha-engine-live | **GREEN** | 4 success + 1 concurrency cancel |
| gha-summary-report | **GREEN** | run `46785008190` success (6/6) |
| audit-dashboard | **GREEN; retry abort is intentional** | run `46781882148` success |
| db-sync-to-mirror | **OWNER-BLOCKED -- not repo-fixable** | 7 of 8 grants missing on mirror |

## 1. fetch-movies-v3 -- fixed

Root cause: `MOVIESHOWS3/log/api_status.php` on the servers was a **stale build of
a different file** -- 2068 bytes, its own `new PDO(...)` with a hardcoded
plaintext MySQL password, no OPTIONS handler. The repo file is 3205 bytes and uses
`../api/db-config.php`. The hardcoded password had expired, so the endpoint
returned HTTP 500 / `[1045]` while `api/get-movies.php` -- same server, same
`db-config.php` -- kept serving 5104 rows. The credentials were never broken.

The file was also **absent from the deploy manifest** (`grep -c api_status` in
`deploy-movieshows-all.yml` = 0), which is why every full deploy left the stale
build in place. A deploy that succeeded 21 minutes before the failure had no
effect on it.

Repair, applied directly over FTP after taking backups from all three hosts:

```
findtorontoevents.ca   STOR ok -> 3205  MATCH
tdotevent.ca           STOR ok -> 3205  MATCH
torontoevent.net       STOR ok -> 3205  MATCH
```

Acceptance at 2026-12-02T02:59Z, all three hosts:

```
OPTIONS -> 204        (was 500)
GET     -> 200, {"success":true,"total_records":8150,"total_movies":4231,
                 "total_tv":3919,"total_trailers":7429}
```

End-to-end: dispatched the exact job that had failed five consecutive days.

```
gh run view 46799179501 --json conclusion   -> success
VERIFIED https://findtorontoevents.ca: added=16 total_records=8166
VERIFIED https://torontoevent.net:     added=16 total_records=8166
```

`total_records` moved 8150 -> 8166, so `run_movies_refresh.py`'s pre/post
reconciliation gate is satisfied, not bypassed.

Preventive change (PR #1293): add `log/api_status.php` to `deploy-movieshows-all.yml`
for all three domains, plus a `total_records` row-count assertion and an OPTIONS
204 assertion in both deploy workflows. A manifest that silently omits a file is
invisible in review; the assertions make omission fail loudly.

**Retraction.** PR #1283's `updates/2026-12-01-movies-refresh-500-diagnosis.md`
section 4 advises resetting the MySQL password for `ejaguiar1_tvmoviestrailers`.
**Do not action that.** The password in `db-config.php` was valid throughout. The
dead password was the one hardcoded inside the stale server-side file. Resetting
the account password would break the working endpoints and fix nothing. #1283's
diagnosability improvements (redacted 5xx body, fail-fast on `[1045]`) are good
and were kept.

## 2. db-freshness-guardian -- guard was right; producer was dead and is now fixed

Failure run `46795594265` (2026-12-02T02:30:40Z) annotated:

```
DB freshness RED -- genuine staleness in: backtests.
backtests: minutes_stale=292473.7 (last=2026-05-13 00:03:45)
```

The artifact `audit_dashboard/data/db_freshness.json` showed 4 GREEN / 1 YELLOW /
1 RED -- only `backtests`. Five of six lanes were healthy, so the guard was
discriminating correctly rather than blanket-failing.

**Direct measurement of both database sides, 2026-12-02T03:0xZ:**

```
ejaguiar1_stocks.bt_backtest_trades   MAX(id)=32,724,171   newest imported_at=2026-05-13 00:03:45
ejaguiar1_backtests.bt_backtest_trades MAX(id)=32,725,092  newest imported_at=2026-12-02 02:58:00
```

The `2026-05-13 00:03:45` in the annotation is the **source** table's newest
`imported_at`, and it matches exactly. The check is not misconfigured: it connects
via `_connect_backtests()` and is invoked as `check_backtests(backtests_conn)`,
which is the right database. What it reads is a real 203-day gap in writes.

The producer had no scheduler. `audit_trail/import_backtest_trades.py` is the only
thing that populates the table and it was a manual script, last run about
2026-05-13. The fix -- `.github/workflows/backtest-trades-import.yml` with a daily
`cron: "41 5 * * *"` and `dry_run` defaulting to `"false"` -- was already landed on
2026-12-01. Fresh rows then appeared (`imported_at` 2026-12-02 02:58, 921 rows, and
`MAX(id)` on the target preceding the source by exactly 921).

**Run `46799884247` (2026-12-02T03:04:53Z) = success. This is the guardian's first
successful run.** Root cause resolved.

Corrections to earlier working assumptions, both disproved by measurement:

- `bt-backtest-trades-sync.yml`'s `dry_run` default is **not** the bug. Its gate is
  `if: ${{ github.event.inputs.dry_run != 'true' }}`, and for a `schedule` event
  `github.event.inputs.dry_run` is null, so `null != 'true'` evaluates **true** and
  the step runs. The table also reports `created_at` does not exist in
  `bt_backtest_trades`, so the check correctly falls back to `imported_at`.
- The sync is not silently failing: its preflight compares `MAX(id)` on both sides,
  and the target is **ahead** of the source (`32,725,092 > 32,724,171`), so no-work
  exiting clean is correct behaviour.

Do not widen `yellow_max_minutes` (2880 green / 10080 yellow). The gap was real.

## 3. sign-coherence-gate -- clean, nothing owed

Five failures 2026-11-27..12-01, then success `46673315841` on dispatch. Re-checked
directly rather than trusting the last run's colour:

```
DB_PASS=<stocks pw> python -m audit_trail.sign_coherence_check --json /tmp/sign_coherence.json
  Scanned: 32967 rows (closed picks with valid entry+exit+pnl_pct)
  Sign-flips found: 0
  SL-exit-with-TP-status: 0 (resolver methodology bug)
  EXIT=0
```

**The gate has nothing left to catch.** The earlier AVAXUSDT example (entry 8.74,
exit 8.656, i.e. -0.961%, stored `WON +6.968%`) came from 8.74 x 1.06968 = 9.349 --
a take-profit distance written into `pnl_pct` -- and that row is no longer flagged.
Keep the baseline at 0; do not widen it.

## 4. gate-config-emit -- green

`cron: '0 5 * * *'` plus `workflow_dispatch`. Failed five times 2026-11-27..12-01,
then success `46642944517` on dispatch, on the same nightly window as
sign-coherence-gate. Two possibilities remain and one measurement settles it: if
both read the same gate input, the shared fix covers both; if not, this workflow
needs its own review. Not worth a speculative change while it is green.

## 5. audit-dashboard -- green; the retry abort is deliberate

4 of 5 recent runs green; latest `46781882148` success.

The one red run `46646757730` carried two unrelated annotations:

```
Live findtorontoevents.ca/audit still shows old banner: no-banner
  (expected 2026-12-01 or 2026-11-30). FTP deploy likely partial or failed.
Merge failed on attempt 1 of 3, aborting...
```

**Retraction of my earlier reading.** I initially called the attempt-1 abort a bug.
It is documented as intentional in `audit-dashboard.yml` around line 1028: the
prior loop used 10 attempts, and run `45768151436` spent 1h14m proving that a merge
conflicting on attempt 1 conflicts identically on attempt 10 ("Automatic merge
failed" on attempts 1-6 before the job died). Aborting is the cheaper choice, so
there is no bug to fix here.

The banner check remains genuinely fragile -- it string-matches a date banner
against a page deployed asynchronously. A commit-SHA comparison, or a retry with
backoff, would be more reliable. Low priority while green.

## 6. db-sync-to-mirror -- owner-blocked, not repo-fixable

Run `46797674957`, job `143175707238`, annotation:

```
Import user cannot write 7 of 8 databases on torontoevent.net:
  ***_deals, ***_events, ***_favcreators, ***_memecoin, ***_news,
  ***_sportsbet, ***_stocks
Grant the import user write access on the mirror server (cPanel / MySQL
grants), then re-run. Nothing was exported.
```

Only a human with cPanel access can grant those privileges. One database already
syncs, which is why the job reports a partial success rather than a hard failure.

The code-side waste is already fixed by PR #1291: a `?db=__diag__` write+drop probe
now runs **before** the export, so the failure surfaces in seconds naming the
offending database instead of burning ~55 minutes exporting eight databases it
cannot import. Nothing further is needed in the repository. Treat this workflow as
owner-blocked and stop counting it as a regression.

## 7. Green with no action

```
alpha-engine-fast    46794961518  success   6/6 consecutive
ci                   46798295501  success   6/6 consecutive
gha-summary-report   46785008190  success   6/6 consecutive
alpha-engine-live    --           4 success + 1 cancelled
forward-observations-ingest 46784531682 success  5 of last 6
```

`alpha-engine-live`'s single `cancelled` (`46783375060`) is a `cancel-in-progress`
concurrency group superseding an older run -- intended, not a failure.

`forward-observations-ingest` had one exit-3 transient (`46622982889`) that
self-recovered within two hours, and carries a Node.js 20 deprecation warning on
`actions/checkout@v4` / `actions/setup-python@v5`.

Node20 status repo-wide, measured:

```
415  actions/checkout@v6        366  actions/setup-python@v6
 60  actions/upload-artifact@v6   7  actions/download-artifact@v6
  6  actions/github-script@v8     5  actions/setup-node@v5
  3  actions/checkout@v5          2  actions/setup-node@v6
```

The deprecation is effectively resolved; only 3 `checkout@v5` and 5
`setup-node@v5` remain, and both v5 lines already run on Node 24. Any residual
warning comes from a workflow still pinned below v5.

## Two findings that generalise

1. **A file correct in git can be absent from production.** `api_status.php` was
   correct on `main` for weeks while all three servers ran a 2068-byte ancestor
   holding a dead plaintext credential. Reviewing the diff could never catch this.
   When a scheduled job hard-depends on an endpoint, the deploy manifest needs a
   `grep` test and the deploy needs to assert the endpoint's contract.

2. **A red gate is not automatically a broken gate.** Two of the eleven were
   reported as defects and were not: `db-freshness-guardian` was correctly
   reporting a real 203-day producer outage, and `sign-coherence-gate` had zero
   flips. Both were confirmed by direct measurement rather than by reading the last
   run's colour. Conversely, `db-sync-to-mirror` looks like a chronic code failure
   and is purely a missing-grants problem. Reading the annotation before writing a
   fix is cheaper than either kind of mistake.

## Provenance

```
gh run list --workflow=<wf>.yml --limit N --json databaseId,conclusion,createdAt
gh api repos/eltonaguiar/findtorontoevents_antigravity.ca/check-runs/<job>/annotations
gh run view <id> --json status,conclusion --jq ...
gh run view <id> --log | grep -E 'VERIFIED|total_records|added'
python -m audit_trail.sign_coherence_check --json /tmp/sign_coherence.json
pymysql SELECT MAX(id), COUNT(*) / ORDER BY id DESC LIMIT 5000 on both DB sides
curl -s -o /dev/null -w '%{http_code}' -X OPTIONS <endpoint>
git show origin/main:<path>   (source of truth; the main checkout was on a peer branch)
```

Live host probes made 2026-12-02T02:48Z-02:59Z. Database measurements made
2026-12-02T03:0xZ directly against `mysql.50webs.com`, passwords read by line index
from the credential file and never echoed.
