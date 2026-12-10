# `meme-scanner-v2`: 176 -> 56 runs/day, and the trap that makes a cron change silently disable a step

## How often things actually run

The repo-wide `created>=` runs query is capped at **1,000 results**, and this repo exceeds that in a day, so a full
24h census is impossible through the API. Rates were therefore computed two ways and checked against each other.

**Asked** (cron arithmetic, 346 scheduled workflows): **3,499 runs/day**. Top of the list:

| workflow | asked/day | cron |
|---|---|---|
| `meme-scanner-v2` | 176 | `6-59/10 * * * *` |
| `realtime-challenge` | 96 | `12-59/15 * * * *` |
| `crypto-signal-engine` | 49 | `39,9 * * * *` |
| 10 others | 48 each | `*/30`, `2 per hour`, etc. |

**Delivered** (per-workflow runs API, last 24h): `meme-scanner-v2` **150** (121 success, 28 failure, 1 cancelled);
`realtime-challenge` **89** (87 success, 2 failure); `crypto-intraday-sim` **49**.

## Why `meme-scanner-v2` gets the throttle and not something else

The scan fires every 10 minutes, but:

- **The deploy cron is hourly** (`29 * * * *`), so data newer than an hour is never served to anyone.
- **The 10-minute cadence bought no freshness.** `meme_scanner.php?action=stats` reports `data_freshness` CRITICAL with
  `last_scan 2026-12-09 21:39` — hours stale while 144 scans/day run — and **28 of 150 runs failed** on
  `::error:: data_freshness is not fresh`.
- **The scanner's output is not worth the cadence**: 153 signals over 130 scans, 4.6% win rate, -0.434% average.

Change: scan `6-59/10 * * * *` (144/day) -> **`7 * * * *` (24/day)**, off the :28/:29 minutes used by the resolve and
deploy crons. Total: **176 -> 56 runs/day**, and the expected failure count drops from 28/day to ~5/day.

## The trap this change walked into

The scan step is guarded by the **literal cron string**:

```yaml
- name: Scan meme coins
  if: github.event.schedule == '6-59/10 * * * *' || inputs.action == 'scan' || inputs.action == 'full'
```

Change the cron without changing that guard and the step **never runs on schedule again** - and nothing fails. The run
stays green, the data freezes, and the only symptom is the staleness the workflow was supposed to catch.

Both were changed together, and a new rule enforces it.

## New rule: Q12 `schedule-string-drift` (P1)

An `if: github.event.schedule == '<cron>'` naming a cron the file does not schedule is a step that can never fire.
Severity P1 because it fails open, silently, under a green badge.

- Two self-test pins: a dangling reference fires, a matching one is silent.
- **Measured across the repo: 0 findings.** The rule adds prevention, not discovery - it caught *my* edit before it
  shipped, which is the point.

## Verification

The cron and guard were verified mechanically (every `github.event.schedule` reference is a live cron), the YAML parses,
and a post-merge dispatch exercises the workflow end to end. The first scheduled fire under the new cron is the next
`07` minute.
