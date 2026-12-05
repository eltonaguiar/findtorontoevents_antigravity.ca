# Minute-0 cron policy: every cron entry, not just hourly ones

**Date:** 2026-12-05
**Tool:** `tools/gha_stagger_minute_zero.py`
**Gate:** `.github/workflows/workflow-lint.yml` → "No cron fires at minute 0"

## What was decided

Every `schedule:` cron entry in `.github/workflows/` is phase-shifted off minute 0 —
daily and weekly pins included. There is no longer an exemption for low-frequency jobs.

## Why the previous policy was wrong

The tool shipped with a `--high-frequency` scope (and CI gated on it) on the argument
that minute-0 contention "only bites when the slot recurs within the hour", so a daily
`0 6 * * *` "has the rest of the hour to itself".

That reasoning does not survive contact with either GitHub's docs or this repo:

- GitHub documents the top of the hour as the busiest scheduling window, where scheduled
  runs are the most likely to be delayed or dropped. Minute 0 is that slot at **every**
  hour, not only for jobs that repeat within the hour.
- 25 daily/weekly crons were still pinned at `:00`, and several shared an hour with each
  other: 06:00 held `backtest-and-deploy`, `torontoevent-backtest-and-deploy`,
  `sec-edgar-fetch` (Sun), `branch-large-file-dup-guard` (Sun) and `claude-gainer-tracker`
  (Sun); 00:00 held `asterdex-paper-trading`, `edge-stability-refresh`,
  `kimi-feb172026-live` and `master-automation-scheduler` (Sun); 14:00 held
  `regime-detector`, `smart-money-tracker` (Sun) and `worldclass-intelligence`.
- This repo runs ~250 workflow runs/hour overall, so a `:00` dispatch is competing with a
  busy account *and* the global scheduler.

Cost of widening is bounded to one field: a daily 06:00 job becomes 06:23. Day-granularity
work does not care about 23 minutes; it does care about being dropped.

## What changed

| File | Change |
|---|---|
| `tools/gha_stagger_minute_zero.py` | Policy stated in the module docstring; `is_high_frequency()` demoted to a diagnostic scope (`--high-frequency` still works for review, no longer the gate). |
| `.github/workflows/workflow-lint.yml` | Gate runs plain `--verify`: a new `0 * * * *`, `0 */N * * *` **or** `0 6 * * *` now fails the build. |
| 20 workflow files | 25 cron entries moved to deterministic hash-derived minutes. |

Minutes are derived from `sha256(filename)`, so the assignment is idempotent and stable
across runs; the hour / day-of-month / month / day-of-week fields, quoting and comments are
preserved byte for byte. Minutes already crowded in this repo (0, 7, 15, 30, 37, 45) are
excluded from the candidate set so the fix does not create a new cluster.

## Verification

```
$ /usr/bin/python3 tools/gha_stagger_minute_zero.py
files changed: 20
cron entries moved: 25

$ /usr/bin/python3 tools/gha_stagger_minute_zero.py --verify
scheduled crons that can still fire at minute 0: 0        # was 25 unscoped, 0 high-frequency-scoped
```

- Second `--dry-run`: moves nothing (idempotent).
- `actionlint` on all 20 changed workflows: clean.
- Every changed file parses with `yaml.safe_load`; the tool itself refuses to write a file
  whose rewrite would not parse (validated in memory before writing).

## Notes / accepted limitations

- Comments that describe a wall-clock time are now slightly off in the minute component
  (`# Daily midnight for the daily-summary job` on a cron that moved to `39 0 * * *`).
  Hour-level intent is unchanged; comments are left alone so the diff stays one field.
- `stocksunify2-ledger-port.yml` carries `# Mon–Fri 21:00 UTC (matches upstream
  daily-audit.yml)`. It moved to 21:24. That comment records intent to mirror the upstream
  job's *schedule*, not to share its exact dispatch second; minute 0 was the shared part
  that mattered least.
- A cron whose minute field is `*` (every minute) is left alone — minute 0 is unavoidable
  there and the tool skips it explicitly in both sweep and verify.
