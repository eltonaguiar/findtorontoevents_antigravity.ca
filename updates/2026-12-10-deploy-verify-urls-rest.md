# The remaining three deploy verifications could not fail either - and one Q7 hit was a comment

## What was wrong

Same shape as `Deploy Battleground to FTP` (fixed in #1897): a step named "Verify ..." that curls the deployed URLs,
**prints** the status codes, and exits 0 whatever they are - with `continue-on-error` on top for two of the three.

| workflow | step | masks |
|---|---|---|
| `Deploy FindCryptoPairs to FTP` | Verify URLs (3 pages) | `continue-on-error` + print-only |
| `[torontoevent.net] Deploy Live Monitor APIs` | Verify endpoints (3 + 1) | print-only |
| `[torontoevent.net] Deploy Rise of the Claw` | Verify deployment (9 dashboards) | `continue-on-error` (with a trailing comment) + print-only |

## Fix

Each now counts 200s and decides:

- **nothing live -> `::error` + exit 1** ("the upload did not land")
- **partly live -> `::warning`** naming the count
- all live -> a one-line `live: N/M` summary

Fail only on a fully dead deploy: FTP mirrors and CDN propagation differ by seconds, and the live-monitor's three
endpoints all sit on the same host, so "partial" there means the whole host is down and is reported as such.

## Verified (stubbed `curl`)

| workflow | all 200 | partial | none 200 |
|---|---|---|---|
| FindCryptoPairs (3 pages) | 0 | 0 | **1** |
| torontoevent Live Monitor (3 endpoints) | 0 | **1** (all three on the same host) | **1** |
| Rise of the Claw (9 dashboards, 2 hosts) | 0 | 0 | **1** |

## A Q7 false positive, fixed in the rule

`torontoevent-deploy-live-monitor.yml` carries the comment
`# Use || true so slow endpoints (pair_fingerprint build) don't fail the step`. Q7 matched `|| true` **inside the
comment** and flagged the step. Q7 now strips shell comments before matching (`#` at line start or after whitespace),
with a pin: an idiom mentioned only in prose is not a swallow.

That is the second time a rule's substring match has been too literal to be right - the `gate-compensated:` ack and the
outcome-reader detection were the first two.

## Corpus effect

| | before | after |
|---|---|---|
| Q7 findings | 9 | **6** |
| blocking violations | 16 | **13** |
| aggregate score | 97.6 | **97.7** |

## Queue

Three gate-shaped steps remain plus three producer steps (`Cross-System Signal Aggregator`, `Daily Miracle DayTrades
Scan`, `DB Sync`, `Meme Coin Scanner v2`, `Pick Data Quality Gate`, `SEC EDGAR`).
