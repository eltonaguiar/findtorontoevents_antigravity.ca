# GitHub Actions health audit — 2026-12-01 04:25Z

**Repo:** `eltonaguiar/findtorontoevents_antigravity.ca` (default branch `main`)
**Window:** 1,000 runs, 2026-11-30 21:45Z → 2026-12-01 04:23Z (6.6 hours)
**Scale:** 214 distinct workflows ran in that window; 410 workflows registered on GitHub; 389 YAML files in the repo.

## Headline

| metric | value |
|---|---|
| success | 973 |
| failure | 13 |
| cancelled | 4 |
| skipped (run level) | 0 |
| workflows whose latest run failed with no later success | **4** |
| workflows failing 3+ consecutively | **2** |
| chronically cancelled | **0** |
| stalled (>90 min in progress) | **1** — but by design |
| manually disabled workflows | **13** |

The estate is not in bad shape: 97.3% of runs succeeded. The problems are concentrated and three of the
four are real bugs rather than flakes.

## 1. Stale failures (latest run failed, no success after)

| Workflow | Conclusion | Age | Run | Root cause | Class |
|---|---|---|---|---|---|
| CI | failure | 0.3h | 46573162168 | `audit_dashboard/data/feature_signals_latest.json: not strict JSON (NaN)` | **BROKEN** |
| Deploy Rise of the Claw Dashboard | failure | 0.5h | 46572209546 | `deploy-pages` found 0 artifacts though upload succeeded | **PLATFORM/FLAKY** |
| DB Freshness Guardian | failure | 1.0h | 46568611155 | Genuine RED: resolver_outputs and backtests stale | **DATA** |
| forward observations ingest | failure | 3.2h | 46551117794 | Watchdog B3: ledger not accruing | **BROKEN** |

### 1a. CI — invalid JSON on main (4 failures today)

`origin/main:audit_dashboard/data/feature_signals_latest.json` contains **3 bare `NaN` tokens**, which is
not valid JSON. Committed by `ff5be3625672 chore(audit): refresh feature_signals [skip ci]`.

The generator is `tools/feature_signals/orchestrator.py`, which writes with:

```python
path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
```

`json.dumps` defaults to `allow_nan=True`, so any `float('nan')` in the payload is emitted as the literal
`NaN`. Python reads it back; every strict parser (and the CI check) rejects it.

**Fix:** `json.dumps(payload, indent=2, allow_nan=False)` plus a sanitiser that walks the payload turning
NaN/inf into `None` (or drop the offending keys). Then regenerate the committed file. One line prevents
recurrence; the file itself needs one regeneration to clear the current failure.

### 1b. Deploy Rise of the Claw — upload succeeded, deploy found nothing

Step trace of run 46572209546:

| # | step | result |
|---|---|---|
| 14 | Upload artifact | **success** |
| 15 | Wait for the pages artifact to be addressable | **success** |
| 16 | Deploy to GitHub Pages | **failure** — "No artifacts named `github-pages` were found" |
| 17 | Verify deployment | skipped |
| 18 | Summary | skipped |

The workflow uploads `_site` via `actions/upload-pages-artifact@v4` and deploys in the *same job*, so the
structure is sound. Upload and addressability both passed, then the deploy API could not see the artifact.
`githubstatus.com` reports all systems operational at audit time, so this is most likely a transient
deploy-pages race rather than a code defect. **Action: one `gh run rerun` to confirm.** If it recurs, the
`deploy-riseoftheclaw` concurrency group (`cancel-in-progress: true`) is the suspect — a cancelled
sibling can leave the artifact unresolvable.

### 1c. DB Freshness Guardian — 7 consecutive failures, and it is right

```
DB freshness RED -- genuine staleness in: resolver_outputs, backtests.
resolver_outputs: minutes_stale=4313.9 (last=2026-11-28 04:04:26)
backtests:        minutes_stale=291114.6 (last=2026-05-13 00:03:45)
```

This is the guardian doing its job, not a broken workflow. But the numbers are serious:

- **backtests last written 2026-05-13 — 202 days stale**
- **resolver_outputs last written 2026-11-28 — 3 days stale**

A 202-day-old backtests table means every backtest-derived number in the dashboard is stale by more than
half a year. The guardian is the only thing surfacing it, and it has now failed seven times in a row —
which means it is at risk of being tuned out as "the noisy one".

**Action:** this is a data-pipeline fix, not a workflow fix. Either the backtest writer is dead or nothing
is scheduled to write it.

### 1d. forward observations ingest — ledger not accruing

Failed step: `Forward-growth watchdog (B3)`. The workflow's own comment describes exactly this failure mode:

> Silent non-accrual is the failure mode this job exists to catch: eligible rows exist, the writer exits 0,
> and the ledger does not grow.

`gh run view --log` returned no output for this run, so the watchdog's specific complaint is not recoverable
from the API. **Action:** rerun with logs retained, or run `tools/forward_growth_watchdog.py` locally against
`reports/forward_observations.jsonl`.

## 2. Recurring failures

| Workflow | Consecutive failures | Note |
|---|---|---|
| DB Freshness Guardian | **7** | genuine staleness, see 1c |
| CI | **4** | single root cause, see 1a |

## 3. Chronic cancellations

**None.** No workflow matched the chronic-cancellation pattern (latest cancelled, ≥4 cancellations in the
last 15 runs, zero successes). The 4 cancellations in the window are ordinary `cancel-in-progress` siblings.

## 4. Stalled jobs

One: **Discord Bot Persistent**, `in_progress` for 165 minutes at audit time.

**Not a problem.** `.github/workflows/discord-bot.yml` sets `timeout-minutes: 355` (5h55m, just under
GitHub's 6-hour cap). A bot that runs for hours is the design. 165 minutes is normal operation.

## 5. Skipped

- **Run level:** zero skipped conclusions in 1,000 runs.
- **Job level:** zero skipped jobs in a 12-run sample.
- The only skips found are consequential — `Verify deployment` and `Summary` skipped *because* the deploy
  failed. That is correct behaviour, not a defect.

## 6. Warnings

No run carried a `neutral` or `action_required` conclusion. The only warning path in the audited workflows
is `forward-observations-ingest.yml`:

```yaml
echo "::warning title=forward-observations::no DB secret — ledger not accruing"
```

That warning is the designed graceful path when DB secrets are absent. Worth confirming it is not what is
firing on the 1d failure, since a missing secret would produce exactly this symptom with no log output.

## 7. Manually disabled workflows (13)

| Workflow | Note |
|---|---|
| AI Leaderboard Refresh | |
| AI Tournament Pipeline — Daily Picks + DB Ingest | |
| Real-Time Battle Test - Eliminate Losers, Optimize Winners | |
| Battleground Mass Backtest (Part 2 - Babies) | |
| **DB Secret Scan** | security-relevant; confirm this was deliberate |
| Fast Stocks Competition High Frequency Scanner | |
| Mermaid Test Deploy | |
| Pick Flow Snapshot (Fast) | |
| Sports Betting Odds Refresh & Auto-Settle | |
| Sports data snapshots | |
| Sports Forensics Weekly | |
| Sports Prediction Market Sync | |
| Sports endpoint smoke + Playwright | |

Twelve of these look like deliberate cost control. **DB Secret Scan** is the one worth a second look: a
disabled credential scanner is a different kind of risk from a disabled backtest.

## Recommended order of work

1. **CI NaN** — one-line generator fix plus one regeneration. Unblocks 4 failures immediately.
2. **Deploy Rise of the Claw** — single rerun to classify flaky vs broken.
3. **backtests 202 days stale** — find why the writer stopped; this affects every dashboard number.
4. **forward observations ingest** — confirm whether the DB secret is present before chasing the watchdog.
5. **DB Secret Scan** — decide whether the disable is still intended.

Nothing here was changed. This is a read-only audit; no workflows were rerun and no code was modified.
