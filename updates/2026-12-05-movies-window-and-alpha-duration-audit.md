# Movies 07:0x failures and ALPHA ENGINE FAST 57-minute claim — two measurements

**Date:** 2026-12-05. No code changed by this note; both items were questions
about existing behaviour.

## 1. Movies: does the 07:0x MySQL-window theory hold?

`origin/main` already carries the fix from #1473 (`cron: '3 9 * * *'`, merged as
`82d2326a`), so the next real scheduled test is **2026-12-06T09:03Z** — still in
the future at the time of this check and therefore **not** verified.

What the logs say, per run, with both hosts probed inside the same job:

| Run | Time (UTC) | findtorontoevents.ca (50webs) | torontoevent.net (GoDaddy) |
|---|---|---|---|
| `47057706458` | 2026-12-03 07:56 | `500`, `[1045] Access denied for user 'ejaguiar1_tvmoviestrailers'@'localhost'` | **VERIFIED**, 8171 records |
| `47287746629` | 2026-12-04 07:15 | `GET 000 / OPTIONS 000` (transport failure — host unreachable) | **VERIFIED**, 8177 records |
| `47492924503` | 2026-12-05 07:13 | `500`, `[1045] … @'localhost'` | **VERIFIED**, 8183 records |
| `46850863013` | 2026-12-02 09:25 | **VERIFIED**, 8169 records | **VERIFIED**, 8171 records |
| `47540899795` | 2026-12-05 16:15 | **VERIFIED**, 8186 records | **VERIFIED**, 8192 records |
| live probe | 2026-12-05 17:12 | `GET 200 / OPTIONS 204`, 8186 records | `GET 200 / OPTIONS 204`, 8192 records |

Three consecutive nightly runs failed, all inside 07:1x–07:5x, and **only** on the
50webs host; the GoDaddy host succeeded at the same instants in all three. Every
run outside that band succeeded on both hosts.

The obvious confound is the deploy-drift story from
`updates/2026-12-02-fetch-movies-api-status-deploy-drift.md` (a stale
`api_status.php` carrying its own dead password). It does not fit here:

- `deploy-movieshows-all` redeployed at 06:48Z on 12-05, i.e. the failing 07:13
  run was already running the freshly deployed build.
- The later redeploy at 12:47Z shipped **identical bytes** —
  `git log origin/main --since=2026-12-04 -- TORONTOEVENTS_ANTIGRAVITY/MOVIESHOWS3/log/api_status.php`
  is empty — so it cannot be what restored the credential at 16:15Z.
- The 12-04 failure was a transport failure, not `[1045]`, on the same host and
  the same night: consistent with host-level nightly maintenance rather than a
  credential inside the file.

**Verdict: the theory holds on the available evidence** — host-scoped and
time-scoped, 3/3 in-band failures on 50webs only, 3/3 out-of-band successes, same
build serving 204/200 at 17:12Z. It is not proven, because a 09:03Z run has not
happened yet; if 2026-12-06T09:03Z fails with `[1045]` on findtorontoevents.ca
while torontoevent.net verifies, the window theory is refuted and the next step
is the server-side credential, not another cron move.

## 2. ALPHA ENGINE FAST: is it really running ~57 minutes against a 60-minute cap?

Measured over the workflow's last 50 runs (`alpha-engine-fast.yml`):

| Metric | Value |
|---|---|
| successful runs | 46 |
| longest successful run | **45.0 min** (2026-12-04T22:11Z) |
| second longest | 41.7 min (2026-12-03T19:15Z) |
| mean successful run | 30.6 min |
| runs ≥ 50 min | **0** |
| failures | 3, all **under 2 min** (07:13 / 08:15 / 09:13Z, platform auth outage — `could not read Username`) |

The 16:13Z run on 2026-12-05 that prompted this check took **34.4 min**, of which
the scan step (`Run Alpha Engine FAST variant`) was 33.5 min
(16:14:03 → 16:47:34); checkout, setup, install and the commit/push steps took
~19 s in total.

A "57 minute" reading is explainable as **wall clock, not run time**: GitHub's
list view shows `createdAt → updatedAt`, which includes queue time before the job
starts. The worst case in the same window is 2026-12-05T10:12Z —
`run_started_at` 10:21Z, 33.0 min of run, 9.2 min queued, 42.2 min of wall clock.
Even that inflation stays under 50 min.

**Verdict: no fix needed.** The 60-minute `timeout-minutes` has ≥15 min of
headroom on the worst measured run, and the cron is hourly at `:03`, so a 45-min
run still leaves the next fire ~15 min of slack. The real defect in this
workflow's recent history is the three startup failures (0.6–0.8 min), not
duration. Re-open only if a run is observed above ~50 min of *run* time
(`run_started_at → updated_at`), which has not happened in 50 runs.
