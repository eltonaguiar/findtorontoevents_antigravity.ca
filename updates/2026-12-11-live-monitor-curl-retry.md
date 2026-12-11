# Live Trading Monitor: retry transient price-fetch timeouts (2026-12-11)

## What was broken

Run 48795321824 (`Live Trading Monitor  Auto Refresh`, 2026-12-11T13:46Z) failed
attempt 1 with `curl: (28) Operation timed out after 45002 milliseconds with 0 bytes
received` against `live_prices.php`. The fetch was a single-shot
`curl --max-time 45` with no retry (`.github/workflows/live-monitor-refresh.yml:43`),
so one slow/cold response from the monitor endpoint failed the whole hourly run —
including all downstream steps, which the step-outcomes gate then (correctly)
reported as missing. The fail-loud design itself is intentional (a green monitor
during an outage is worse than a red one) and is unchanged.

## What changed

One line in `.github/workflows/live-monitor-refresh.yml` (Fetch live prices step):

```
curl -sS --max-time 45 --retry 2 --retry-delay 10 --retry-all-errors --fail-with-body
```

The GET price fetch is idempotent. Worst case is now ~45s x 3 attempts + 2 x 10s
delays ≈ 155s, inside the job's `timeout-minutes: 5`; the common case succeeds on
attempt 1 (attempt 2 of run 48795321824, a manual rerun, fetched in ~4s). After
retries are exhausted the existing `exit 1` + `::error::live-monitor-unreachable::`
path is preserved — no `|| true`, no masking.

## How it was verified

- `yaml.safe_load` parses the workflow (jobs `live-refresh`, `hour-learning`).
- `git diff` is exactly the one curl line; no test pins this workflow
  (`grep live-monitor-refresh tests/` → no hits).
- Post-merge proof: next scheduled `Live Trading Monitor  Auto Refresh` runs on
  this code; a transient endpoint slowdown should now self-heal inside the run
  instead of failing it. PR CI (full suite) gates the merge.
