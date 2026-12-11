# pip wheel cache, measured batch: only where the install is long enough to pay

**Date:** 2026-12-10 — #2015 established break-even at roughly 12–15s of install time. This batch applies that rule instead of the old
"every uncached workflow" rule.

## How targets were chosen

For each of 119 remaining uncached candidates, I read the **install-step duration from its most recent run** (step timings via the API)
before touching anything. 26 had been measured when this batch was cut; these ten cleared 12s:

| install | workflow |
|---|---|
| **236s** | `incubator-pipeline` |
| 37s | `growth-stock-screener-daily` |
| 29s | `full-suite-timing` |
| 28s | `forward_test` |
| 27s | `hierarchical-bayes` |
| 16s | `hindsight-learner` |
| 14s | `forward-signal-scanner` |
| 13s | `genome-evolution` |
| 12s | `hyro-bridge-regen` |
| 12s | `forward-tracking-v2` |

Below the line for contrast: `futures-agent` 10s, `ghcopilot-paper-monitor` 9s, `fx-cost-overlap` 6s, `hourly-master-picks` 5s,
`forward-observations-ingest` 4s — deliberately **not** cached.

`incubator-pipeline` at 236s is the case this whole exercise exists for: it re-downloads a scientific stack every run. Even a partial
hit should return a large fraction of four minutes.

## Verification

10/10 programmatic: YAML parses with a non-empty `jobs` map; exactly one `Cache pip wheels` step; its index precedes the step whose
`run:` contains the install.

## Claim discipline

Configured, not proven. The key is shared (`pip-${os}-${hashFiles('**/requirements*.txt')}-wheel-v1`), so these should hit on their first
run — `crypto-intraday-sim` did. The **size** of the saving for each is unmeasured until its next run; `incubator-pipeline` is the one
worth checking first, because 236s of install is where a 5s overhead is irrelevant and a multi-minute saving is plausible.

## Remaining candidates

~109 still unmeasured or below threshold. They get measured first, added second — no more blanket batches.
