# GitHub Actions triage — the non-success queue, 2026-12-01

Scope: every run in `eltonaguiar/findtorontoevents_antigravity.ca` matching the
operator's "not successful" filter, fetched via REST in two windows
(~11,000 runs, 2026-11-28 14:47Z → 2026-12-01 08:30Z).

## The queue is small; one workflow is most of it

| cluster | failures | share |
|---|---|---|
| **DB Freshness Guardian** | **49** | **~55%** |
| forward observations ingest | 7 | 8% |
| Discord Bot Persistent | 7 (cancelled) | 8% |
| Deploy Rise of the Claw Dashboard | 7 | 8% |
| ALPHA ENGINE Live Autonomous Scanner | 4 | 4% |
| DB Sync to mirror / Gate Config Emit / Sign-Coherence Gate / Master Scheduler / pages build | 2 each | 10% |
| everything else (20 workflows) | 1 each | 7% |

Total non-success across the sampled window: ~180, of which ~67 `failure`, ~19
`cancelled`, 1 `skipped`. The rest were in-progress at fetch time.

**So the honest headline is not "410 workflows are broken".** It is: one
otherwise-correct guard is failing hourly because its upstream is dead, and that
repetition is burying a genuine signal in noise.

---

## Cluster 1 — DB Freshness Guardian: the guard is RIGHT, the resolver is dead

49 failures in ~2.5 days, i.e. every single hourly run. The verdict step says:

```
##[error]DB freshness RED -- genuine staleness in: resolver_outputs, backtests.
resolver_outputs: minutes_stale=4532.5 (last=2026-11-28 04:04:26);
backtests: minutes_stale=291333.2 (last=2026-05-13 00:03:45)
```

**This is not a bug in the guard.** Thresholds are 12h (resolver) and 168h
(backtests); the data is 75h and 202 days stale. Do not raise the thresholds to
make it green — that would convert a working alarm into decoration.

The upstream pipeline *runs and succeeds* hourly, which is what makes this
confusing. Its own log explains it:

```
OUTCOME RESOLVER REPORT
  Total closed picks:    2230
  Unresolved found:      30
  Successfully resolved: 0
  No price available:    30
```

and the MySQL mirror step:

```
[live_picks_tracker/live_picks]   picks=0,    outcomes=0
[alpha_engine] active:            picks=42,   outcomes=0
[alpha_engine] closed:            picks=79,   outcomes=3
[battleground] closed:            picks=1450, outcomes=0
[ml_battleground_system_f_clawsofdoom] closed: 627, outcomes=0
[crypto_signal_engine] closed:    picks=68,   outcomes=0
New picks inserted: 137753
New outcomes inserted: 3
```

**Root cause: closed picks are not being resolved because price lookup returns
nothing.** 3,224 closed picks across four systems have essentially no outcomes
(3 of 2,230). The resolver exits 0, so nothing upstream knows it is a no-op — and
because it exits 0, the freshness guard is the *only* thing that notices.

Two follow-on defects visible in the same run:

1. `[warning]Post-commit backfill summary query skipped ((2013, 'Lost connection
   to MySQL server during query (timed out)'))` — the summary query itself times
   out, so even the partial success is unreported.
2. The workflow's own comment already names the suspicion: "yfinance IP-blocked
   from the runner → 0 prices → in-script fail-closed guard". That guard protects
   against a *mass skip* but not against resolving *zero*, which is the state the
   system has been in for 75 hours.

**Recommended next step:** treat this as a data-path outage, not a CI problem.
The question to answer is why `outcome_resolver` gets no price for 30/30
unresolved picks while `active_picks_sync` claims to use the same source. Until
that is fixed, the audit dashboard's forward win rate is computing on a ledger
that has stopped advancing.

---

## Cluster 2 — forward observations ingest: the 412, still unfixed on `main`

```
ERROR: ingestion unavailable (RuntimeError: forward read endpoint HTTP 412: denied by modsecurity)
##[error]Process completed with exit code 3.
```

The fix (server-side cohort cache + paged serving so the ingest query stops
timing out under the response-size/duration limit that trips mod_security) is
committed on `ml/calibration-by-config` (`4ec3148f232b`), documented in
`updates/2026-12-01-forward-ingest-412-cache.md`, and `php -l` clean. It has no
effect because the workflow pins `ref: main`.

**This one is blocked on a merge, not on code.** It will stay red until the fix
reaches `main`. Note the fix is *not* end-to-end verified — this sandbox has no
`DB_SCRIPT_TOKEN`, so the refresh path was never exercised against the real DB.
The diagnosis rests on elimination (PHP never emits 412; a bad token yields 403).

---

## Cluster 3 — Deploy Rise of the Claw: a rate-limited victim with a lying error

```
{"message": "API rate limit exceeded for user ID 38769710...", "status": "403"}
0 'github-pages' artifact(s) visible
attempt 15/15: {...rate limit...}
##[error]no 'github-pages' artifact visible after 75s; not calling deploy-pages
```

The deployment did not fail because the artifact was missing. It failed because
**every artifact-listing call was rejected with HTTP 403** — the repo's shared
REST quota was exhausted — and the retry loop then reported "0 artifacts
visible", which reads as a build problem. It also burns 15 retries against an
endpoint that is rate-limited rather than transiently unavailable.

This workflow was previously verified green, then regressed, and the cause is
outside it: quota exhaustion.

---

## The cross-cutting issue: REST quota, not code

`gh api rate_limit` at 08:45Z showed **2,504 / 5,000 remaining**, with resets only
hourly. The repo produces roughly **170 workflow runs per hour** (11,000 runs
spanning ~66 hours), each making several REST calls, all against one user ID.
Multiple workflows now depend on that budget:

- `deploy-riseoftheclaw` → 403 on artifact listing
- `safe_push.sh` → `Token preflight bypassed (HTTP 403: API rate limit exceeded)`,
  so it pushes blind and relies on the retry ladder
- my own audit pagination consumed a large share of the current hour

Any workflow that decides pass/fail from an API response must distinguish
**"403 rate-limited"** from **"artifact genuinely absent"**, or it will report
fabricated conclusions during exactly the periods when the system is busiest.
That is a real correctness bug in `deploy-riseoftheclaw`, independent of quota.

---

## What to do, in order

1. **Fix the resolver's price path** — 3,224 closed picks with no outcomes is the
   only item here that corrupts data rather than merely annoying a dashboard.
2. **Merge the 412 fix to `main`** — removes a daily red with no code work left.
3. **Make `deploy-riseoftheclaw` honest about 403** — stop retrying a rate-limited
   endpoint 15 times; fail with the actual cause.
4. **Reduce REST burn** — the repo asks GitHub ~170 times an hour for run state;
   most of those calls are not load-bearing.
5. Leave the Discord Bot cancellations alone; `cancel-in-progress` is doing what
   it was configured to do.
