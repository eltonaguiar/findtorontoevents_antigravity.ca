# The digest could only see ~3 hours of a 415-workflow repo

## What was wrong

`gha-failure-digest.yml` sweeps `gh run list --limit 300` and reports the latest
run of every workflow **it saw**. That is a coverage statement, not a health
statement, and nobody had written down the arithmetic:

| Fact | Value |
|---|---|
| Commit/run rate | ~2,400 runs/day (`git rev-list --count origin/main --since=24.hours`) |
| Old scan window | 300 runs ≈ **3 hours** |
| Workflow records | **415** |
| Workflows the 2026-12-04 02:42Z body actually saw | **143** |
| Known reds older than 3h | **7 of 9** |

So a red that is not refreshed inside the window never appears, however good the
filtering is. The 04:39Z run is the proof in both directions: it listed 4 reds and
**0 excluded** — not because the filter had nothing to do, but because all five
non-live reds from the census (11h to 4,365h old) were outside the window.

## What changed (interim)

Default scan limit `300 → 1000` in three places (the `workflow_dispatch` input, the
`SCAN_LIMIT` env fallback, and the `--limit` fallback). 1000 runs ≈ **10 hours**,
which is enough to see a daily cron and costs 10 REST pages instead of 3 — well
inside `github.token`'s own 1000/hr bucket.

The header now carries the arithmetic and names the correct shape so the next
person does not have to rediscover it.

## What this does NOT fix

It is still a window. "Every active workflow has a current conclusion" needs a
**per-workflow census** — `runs?per_page=1` for each of the 415 records (~415
calls ≈ 41% of a 1000/hr bucket) on a slower cadence (6-hourly), written to an
artifact. That is the only form that answers the question the digest issue is being
used to answer. It is deliberately not in this PR: it is a new scheduled job with
its own API budget, not a parameter change.

## Verification

- `yaml.safe_load` parses; `workflow_dispatch.inputs.limit.default == '1000'`.
- The sweep step's `run:` contains `--limit "${SCAN_LIMIT:-1000}"` and its
  `SCAN_LIMIT` env falls back to `'1000'` — asserted programmatically, so a future
  edit that changes only one of the three cannot pass unnoticed.
- Not executed end-to-end here: the account's REST bucket was drained by the
  earlier live runs (0/5000 at 04:54Z). The next scheduled run (06:37Z) is the
  first with the wider window; its `workflows seen:` line should be materially
  higher than 143.
