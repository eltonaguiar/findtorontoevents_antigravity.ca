# 2026-12-11 — daily picks commit could never land; watchdog redded on one non-JSON body

Rebased onto `origin/main` `7d73fa07974` after parallel agents merged their PRs. The
`connect_timeout` class (#2123) is already fixed on main by #2134, so this change
carries only the two defects that were still live.

## 1. #2125 — `daily-top-picks-filter` green every 4 h, data commit never landed

**Broken.** `audit_dashboard/data/daily_top_picks_filter.json` on main still reads
`generated_at: 2026-12-05T08:26:18.615749+00:00`, `robust_panel: ["kimi_direct"]`,
`n_picks: 0`.

The commit step does `git add`, `git commit`, then up to five rounds of

```
git fetch --depth=1 origin main && git rebase origin/main && git push origin main
```

with `git rebase --abort` between rounds. The checkout *is* the base the commit was
made on, so any run where another generator had already rewritten the same JSON
produced an add/add conflict on replay — deterministically, every round. The loop then
printed a `::warning::` and `exit 0`, so the job stayed green while the file never
moved.

**Changed.** The step now calls `.github/scripts/safe_commit_push.sh` with
`SAFE_COMMIT_INDEX_ONLY=1` (the pattern `crypto-intraday-sim.yml` uses for generated
data). That mode fetches the current origin tip and builds a commit whose parent is
that tip and whose tree is origin's tree with only this path replaced, so there is no
rebase and no add/add. It exits 0 by itself when origin already holds identical bytes,
replacing the old "no changes" guard.

**Not yet verified at runtime.** The fix can only be proven by a 4-hourly run whose
commit moves `generated_at` past 2026-12-05. That is the post-merge check.

## 2. #2110 (watchdog half) — one non-JSON 200 was a verdict

**Broken.** `Deploy Health Watchdog` was the only failing workflow in the last 300
runs (run `48774165536`, 11:33Z; green again 19 minutes later). `classify()` treats a
200 with a non-JSON body as `fail`, and `probe()` returned that first sample with no
retry — transport errors were retried, but a non-JSON body never raises one. The shared
host answers torontoevent.net with an HTML/empty body intermittently from hosted
runners while probes from outside returned JSON 12/12.

The same red also printed the credential hint `drift + 1045 in the same check` when
neither `1045` nor `503` appeared anywhere in the log, because the hint fired on any
`drift and failures` pair. At the 100-secret cap, following that advice would overwrite
a working credential.

**Changed.** `tools/deploy_health_watchdog.py`:

- `probe()` retries a 200 whose body does not parse as JSON, within the same `attempts`
  budget used for transport errors. `classify()` is untouched, so "200 but body is not
  JSON" still fails — but only when *every* attempt is non-JSON. HTTP error statuses
  are still returned immediately (deterministic).
- the hint moved into `failure_hint(drift, failures)` and returns `""` unless a failure
  reason actually contains `1045` or `503`.

**Tests.** `tests/test_deploy_health_watchdog.py` gained four cases: non-JSON then JSON
passes on attempt 2; non-JSON on all attempts still fails; the hint is silent for a
transient non-JSON failure even with drift present; the hint requires drift plus a real
1045/503.

## Verification

- `python3 -m pytest tests/test_deploy_health_watchdog.py -q` → 12 passed
- `actionlint .github/workflows/daily-top-picks-filter.yml` → OK
- `py_compile tools/deploy_health_watchdog.py` → OK
- PR checks on the merge commit: actionlint, conflict-marker-scan, gitleaks, f821, guard

## Related, already fixed on main

#2123 (`connect()` re-passing `connect_timeout`) landed via #2134 with
`tests/test_no_double_connect_timeout.py`. This change does not touch it.
